"""Lane C: email guess patterns + domain mail profile.

patterns(first, last, domain) -> list[str]
    Ranked, deduped candidate mailbox addresses (max 12). Ranked by
    real-world frequency: first.last, firstlast, flast, firstl, f.last,
    last.first, first_last, ... Output is candidates only -- never
    confirmed mailboxes.

domain_profile(domain) -> dict
    {"mx": [str], "provider": "google|microsoft|other|unknown",
     "catch_all": "unknown|likely|unlikely", "verify_supported": bool,
     "gaps": [str], "source": str, "fetched_at": str}
    catch_all is "unknown" unless a bounded SMTP RCPT probe on port 25
    (6 s budget) actually completed. A filtered port 25 yields "unknown"
    and is never claimed as measured. No SMTP message (DATA) is ever sent.

propose(first, last, domain) -> dict
    patterns() + domain_profile(); "verified" is always False.
"""

from __future__ import annotations

import asyncio
import socket
import unicodedata
from datetime import datetime, timezone

import dns.exception
import dns.resolver

USER_AGENT = "Nomen/0.1 (self-hosted identity intelligence)"

# Ranked by real-world frequency. Dedup applied after rendering.
_TEMPLATES: tuple[str, ...] = (
    "{first}.{last}",
    "{first}{last}",
    "{f}{last}",
    "{first}{l}",
    "{f}.{last}",
    "{last}.{first}",
    "{first}_{last}",
    "{last}{first}",
    "{l}.{first}",
    "{first}",
    "{last}",
    "{last}{f}",
)
_MAX_PATTERNS = 12
_SMTP_TIMEOUT = 6.0
_PROBE_LOCAL = "nomen-rcpt-probe-unresolvable-user"


def _norm(name: str) -> str:
    """Lowercase, strip diacritics, keep alphanumerics only."""
    return "".join(
        ch
        for ch in unicodedata.normalize("NFKD", (name or "").lower())
        if ch.isalnum()
    )


def _norm_domain(domain: str) -> str:
    return "".join(
        ch for ch in (domain or "").lower().strip() if ch.isalnum() or ch in ".-"
    )


def patterns(first: str, last: str, domain: str) -> list[str]:
    f = _norm(first)
    l = _norm(last)
    d = _norm_domain(domain)
    if not f or not l or not d:
        return []
    ctx = {"first": f, "last": l, "f": f[:1], "l": l[:1]}
    seen: set[str] = set()
    out: list[str] = []
    for tpl in _TEMPLATES:
        local = tpl.format(**ctx)
        if not local or local in seen:
            continue
        seen.add(local)
        out.append(f"{local}@{d}")
        if len(out) >= _MAX_PATTERNS:
            break
    return out


async def _mx_records(domain: str) -> list[str]:
    try:
        answers = dns.resolver.resolve(domain, "MX")
        hosts = [str(r.exchange).rstrip(".") for r in sorted(answers, key=lambda r: r.preference)]
        # RFC 7505 null MX (".") means "no mail service here" — drop it.
        return [h for h in hosts if h and h != "."]
    except Exception as exc:  # fail soft: DNS may be blocked or NXDOMAIN
        return []  # caller records the gap


def _provider(mx_hosts: list[str]) -> str:
    joined = " ".join(h.lower() for h in mx_hosts)
    if any(s in joined for s in ("google.com", "googlemail.com")):
        return "google"
    if any(s in joined for s in ("outlook.com", "office365.com")):
        return "microsoft"
    if mx_hosts:
        return "other"
    return "unknown"


async def _read_line(reader: asyncio.StreamReader) -> str:
    line = await reader.readline()
    return line.decode(errors="replace").strip()


async def _smtp_catch_all(mx_host: str, domain: str) -> dict:
    """RCPT TO probe against mx_host. Never sends DATA (no message)."""
    result = {"catch_all": "unknown", "verify_supported": False, "error": None}

    async def _converse() -> None:
        reader, writer = await asyncio.open_connection(mx_host, 25)
        result["verify_supported"] = True  # TCP 25 answered
        try:
            await asyncio.wait_for(_read_line(reader), timeout=4.0)  # banner
            writer.write(b"HELO nomen.local\r\n")
            await writer.drain()
            await asyncio.wait_for(_read_line(reader), timeout=4.0)
            writer.write(b"MAIL FROM:<nomen@probe.invalid>\r\n")
            await writer.drain()
            await asyncio.wait_for(_read_line(reader), timeout=4.0)
            writer.write(f"RCPT TO:<{_PROBE_LOCAL}@{domain}>\r\n".encode())
            await writer.drain()
            reply = await asyncio.wait_for(_read_line(reader), timeout=4.0)
            code = int(reply[:3]) if reply[:3].isdigit() else 0
            result["catch_all"] = "likely" if code == 250 else ("unlikely" if code == 550 else "unknown")
        finally:
            try:
                writer.write(b"QUIT\r\n")
                await writer.drain()
            except Exception:
                pass
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass

    try:
        await asyncio.wait_for(_converse(), timeout=_SMTP_TIMEOUT)
    except asyncio.TimeoutError:
        result["error"] = "TimeoutError"
    except Exception as exc:  # connection refused / filtered / DNS fail
        result["error"] = type(exc).__name__
    return result


async def domain_profile(domain: str) -> dict:
    fetched_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    domain = (domain or "").strip().lower()
    gaps: list[str] = []
    mx_hosts: list[str] = []
    if domain:
        mx_hosts = await _mx_records(domain)
    if not mx_hosts and domain:
        gaps.append("no MX records published")
    catch_all = "unknown"
    verify_supported = False
    if mx_hosts:
        probe = await _smtp_catch_all(mx_hosts[0], domain)
        catch_all = probe["catch_all"]
        verify_supported = probe["verify_supported"]
        if probe["error"]:
            gaps.append(f"SMTP probe {probe['error']}")
        if not verify_supported:
            gaps.append("port 25 not reachable -- catch-all not measured")
    return {
        "mx": mx_hosts,
        "provider": _provider(mx_hosts),
        "catch_all": catch_all,
        "verify_supported": verify_supported,
        "gaps": gaps,
        "source": "MX DNS + SMTP RCPT probe",
        "fetched_at": fetched_at,
    }


async def propose(first: str, last: str, domain: str) -> dict:
    addrs = patterns(first, last, domain)
    return {
        "patterns": [{"address": a, "rank": i + 1} for i, a in enumerate(addrs)],
        "domain": await domain_profile(domain),
        "verified": False,
        "note": "addresses are candidates, not confirmed mailboxes",
    }
