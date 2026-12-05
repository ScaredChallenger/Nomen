"""Origin hunt composite: crt.sh subdomains + favicon + TLS clustering.

Given a domain, enumerate its known subdomains from crt.sh, resolve each host,
fetch its favicon hash and leaf TLS certificate, and score every host against
the apex (the domain itself) so origin-like hosts surface first:

    favicon matches apex          +3
    cert serial matches apex      +3
    cert CN/issuer matches apex   +2
    not behind a known CDN        +2
    shares a /24 with an apex IP  +1

Every point is recorded in ``reasons``. Hosts are clustered by shared favicon
hash, certificate serial, or /24 prefix (groups of two or more hosts only).

Fail-soft: every network call is wrapped, errors are recorded in ``gaps`` and
nothing is raised. No port scanning, no HTTP POST, no certificate pinning
bypass, no external geo API per host.

Accuracy limits: CDN detection is heuristic (static host-name table plus
reverse-DNS hints from socket.gethostbyaddr); ASN information is unavailable
without an external geo API, which the contract rules out per host. crt.sh is
slow and may be rate limited or blocked.

Public fields:
    domain        lowercased target domain
    apex          {"ips", "favicon_mmh3", "cert"} for the domain itself
    candidates    one dict per resolved host with score + reasons
    clusters      {"key", "value", "hosts"} groups of 2+ hosts
    checked       hosts actually probed
    skipped       hosts not probed (max_hosts cap or budget exhausted)
    gaps          anything that could not be checked
    source        "crt.sh+favicon+tls"
    fetched_at    ISO 8601 UTC
"""

from __future__ import annotations

import asyncio
import re
import socket
import time
from datetime import datetime, timezone
from functools import lru_cache
from typing import Any
from urllib.parse import urlparse

from fingerprint.sources.crtsh import subdomains as _crtsh_subdomains
from fingerprint.sources.favicon import fingerprint as _favicon_fingerprint
from fingerprint.sources.tls_cluster import cert_fingerprint as _cert_fingerprint

_SOURCE = "crt.sh+favicon+tls"
_PORT = 443
_FAVICON_PATH = "/favicon.ico"
_MAX_IPS_PER_HOST = 8
# Fallback hostnames when certificate transparency is unavailable, in the order
# this kind of estate usually exposes them.
_COMMON_HOSTS = ("www", "api", "mail", "dev", "staging", "admin", "cdn", "static", "app", "portal")

_MAX_GAPS = 30

# Static CDN table: family -> host-name / reverse-DNS substrings. Checked
# against the candidate host and PTR names of its IPs. No external geo API.
_CDN_TABLE: dict[str, tuple[str, ...]] = {
    "cloudflare": ("cloudflare.com", "cloudflare.net"),
    "akamai": ("akamaiedge.net", "akamaitechnologies.com", "edgekey.net", "edgesuite.net"),
    "cloudfront": ("cloudfront.net",),
    "fastly": ("fastly.net", "fastly.com"),
    "azure": ("azure.com", "azurefd.net", "azureedge.net", "trafficmanager.net", "cloudapp.azure.com", "windowsazure.com"),
    "google": ("google.com", "googleapis.com", "ggpht.com", "gvt1.com", "googleusercontent.com"),
    "imperva": ("imperva.com", "incapsula.com", "incapdns.net"),
    "sucuri": ("sucuri.net", "sucuriwaf.com"),
    "stackpath": ("stackpath.com", "stackpathdns.com", "highwinds.com", "maxcdn.com", "netdna-cdn.com"),
}

# Published provider ranges catch fronted hosts whose PTR says nothing.
# ipaddress parsing is cached because every candidate checks every range.
_CDN_CIDRS: dict[str, tuple[str, ...]] = {
    "cloudflare": (
        "173.245.48.0/20", "103.21.244.0/22", "103.22.200.0/22", "103.31.4.0/22",
        "141.101.64.0/18", "108.162.192.0/18", "190.93.240.0/20", "188.114.96.0/20",
        "197.234.240.0/22", "198.41.128.0/17", "162.158.0.0/15", "104.16.0.0/13",
        "104.24.0.0/14", "172.64.0.0/13", "131.0.72.0/22",
    ),
    "fastly": ("151.101.0.0/16", "199.232.0.0/16"),
    "cloudfront": ("13.32.0.0/15", "13.224.0.0/14", "52.84.0.0/15", "54.182.0.0/16"),
}

_FAMILIES = tuple(sorted(_CDN_TABLE))


@lru_cache(maxsize=512)
def _cdn_ranges() -> tuple[tuple[str, Any], ...]:
    from ipaddress import ip_network

    out: list[tuple[str, Any]] = []
    for family, cidrs in _CDN_CIDRS.items():
        for cidr in cidrs:
            try:
                out.append((family, ip_network(cidr)))
            except ValueError:
                continue
    return tuple(out)


def cdn_by_ip(ips: list[str]) -> tuple[bool, str | None]:
    """Provider name when any address falls inside a published CDN range."""
    from ipaddress import ip_address

    for raw in ips or []:
        try:
            addr = ip_address(raw)
        except ValueError:
            continue
        for family, net in _cdn_ranges():
            if addr in net:
                return True, family
    return False, None


def cdn_family(host: str, ptr_names: list[str] | None = None) -> tuple[bool, str | None]:
    """Return (behind_cdn, family_name) using static table + PTR hints."""
    haystack = host.lower() + " " + " ".join(ptr_names or []).lower()
    for family in _FAMILIES:
        for kw in _CDN_TABLE[family]:
            if kw in haystack:
                return True, family
    return False, None


def ip24_prefix(ip: str) -> str | None:
    """First three octets of an IPv4 address, else None."""
    parts = ip.split(".")
    if len(parts) == 4 and all(part.isdigit() for part in parts):
        return ".".join(parts[:3])
    return None


async def _resolve(host: str, timeout: float) -> list[str]:
    """Resolve host to IP strings (IPv4 and IPv6), capped, fail-soft."""
    if timeout <= 0:
        return []
    loop = asyncio.get_running_loop()
    try:
        infos = await asyncio.wait_for(
            loop.run_in_executor(None, socket.getaddrinfo, host, _PORT), timeout
        )
    except Exception:
        return []
    ips: list[str] = []
    seen: set[str] = set()
    for _fam, _type, _proto, _cname, sockaddr in infos:
        ip = sockaddr[0]
        if ip in seen:
            continue
        seen.add(ip)
        ips.append(ip)
        if len(ips) >= _MAX_IPS_PER_HOST:
            break
    return ips


async def _ptr_name(ip: str, timeout: float) -> str | None:
    """Reverse-DNS name for an IP, fail-soft."""
    if timeout <= 0:
        return None
    loop = asyncio.get_running_loop()
    try:
        result = await asyncio.wait_for(
            loop.run_in_executor(None, socket.gethostbyaddr, ip), timeout
        )
        return result[0]
    except Exception:
        return None


def _apex_cert(raw: dict[str, Any]) -> dict[str, Any] | None:
    if not isinstance(raw, dict) or "error" in raw:
        return None
    return {key: raw.get(key) for key in ("sha256", "serial", "cn", "issuer", "sans")}


def _candidate_cert(raw: dict[str, Any]) -> dict[str, Any] | None:
    if not isinstance(raw, dict) or "error" in raw:
        return None
    return {key: raw.get(key) for key in ("sha256", "serial", "cn", "issuer")}


async def _probe_host(
    host: str,
    deadline: float,
    sem: asyncio.Semaphore,
    gaps: list[str],
) -> dict[str, Any]:
    """Probe one host: DNS, PTR, favicon, TLS cert. Fail-soft."""

    def remaining() -> float:
        return max(0.0, deadline - time.monotonic())

    out: dict[str, Any] = {"host": host}
    if remaining() <= 0:
        out["skipped_budget"] = True
        return out

    async with sem:
        if remaining() <= 0:
            out["skipped_budget"] = True
            return out

        ips = await _resolve(host, remaining())
        out["ips"] = ips
        if not ips:
            gaps.append(f"dns {host}: unresolved")

        ptr_names: list[str] = []
        if ips:
            t = remaining()
            per_ip = max(0.5, t / max(len(ips), 1))
            names = await asyncio.gather(
                *[_ptr_name(ip, per_ip) for ip in ips]
            )
            ptr_names = [name for name in names if name]

        cdn, family = cdn_family(host, ptr_names)
        if not cdn and out["ips"]:
            cdn, family = cdn_by_ip(out["ips"])
        out["cdn"] = cdn
        out["cdn_name"] = family

        t = remaining()
        if t > 0:
            try:
                fav = await asyncio.wait_for(
                    _favicon_fingerprint(f"https://{host}{_FAVICON_PATH}"), min(15.0, t)
                )
            except Exception as exc:
                fav = {"error": f"{type(exc).__name__}: {exc}"}
            if "error" in fav:
                gaps.append(f"favicon {host}: {fav['error']}")
                out["favicon_mmh3"] = None
            else:
                out["favicon_mmh3"] = fav.get("mmh3")
        else:
            out["favicon_mmh3"] = None
            gaps.append(f"favicon {host}: budget exhausted")

        t = remaining()
        if t > 0:
            try:
                cert = await asyncio.wait_for(_cert_fingerprint(host), min(15.0, t))
            except Exception as exc:
                cert = {"error": f"{type(exc).__name__}: {exc}"}
            if "error" in cert:
                gaps.append(f"cert {host}: {cert['error']}")
                out["cert"] = None
            else:
                out["cert"] = _candidate_cert(cert)
        else:
            out["cert"] = None
            gaps.append(f"cert {host}: budget exhausted")

    return out


def _score_candidate(cand: dict[str, Any], apex: dict[str, Any]) -> tuple[int, list[str]]:
    """Additive score of one candidate against the apex; every point listed."""
    score = 0
    reasons: list[str] = []

    if apex["favicon_mmh3"] is not None and cand["favicon_mmh3"] == apex["favicon_mmh3"]:
        score += 3
        reasons.append("favicon matches apex (+3)")

    apex_cert = apex["cert"] or {}
    cand_cert = cand["cert"] or {}
    if apex_cert.get("serial") and cand_cert.get("serial") == apex_cert["serial"]:
        score += 3
        reasons.append("cert serial matches apex (+3)")

    if apex_cert and cand_cert:
        matched = False
        for field in ("cn", "issuer"):
            if apex_cert.get(field) and cand_cert.get(field) == apex_cert[field]:
                matched = True
                break
        if matched:
            score += 2
            reasons.append("cert CN/issuer matches apex (+2)")

    # A host that never resolved proves nothing: do not award the "direct"
    # points for an address we could not reach or identify.
    if cand["ips"] and not cand["cdn"]:
        score += 2
        reasons.append("not behind a CDN (+2)")
    elif not cand["ips"]:
        reasons.append("unresolved, no address to score")

    apex_prefixes = {ip24_prefix(ip) for ip in apex["ips"]} - {None}
    cand_prefixes = {ip24_prefix(ip) for ip in cand["ips"]} - {None}
    if apex_prefixes and cand_prefixes & apex_prefixes:
        score += 1
        reasons.append("shares /24 with apex IP (+1)")

    return score, reasons


def _clusters(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Group candidates by shared favicon hash, cert serial, or /24 prefix."""
    groups: dict[str, dict[str, set[str]]] = {"favicon": {}, "cert": {}, "ip24": {}}
    for cand in candidates:
        host = cand["host"]
        if cand["favicon_mmh3"] is not None:
            groups["favicon"].setdefault(str(cand["favicon_mmh3"]), set()).add(host)
        cert = cand["cert"] or {}
        if cert.get("serial"):
            groups["cert"].setdefault(cert["serial"], set()).add(host)
        for ip in cand["ips"]:
            prefix = ip24_prefix(ip)
            if prefix:
                groups["ip24"].setdefault(prefix, set()).add(host)

    clusters: list[dict[str, Any]] = []
    for key in ("favicon", "cert", "ip24"):
        for value, hosts in groups[key].items():
            if len(hosts) >= 2:
                clusters.append(
                    {"key": f"{key}:{value}", "value": value, "hosts": sorted(hosts)}
                )
    clusters.sort(key=lambda item: (item["key"], item["value"]))
    return clusters


_HOST_RE = re.compile(
    r"(?=.{1,253}$)"
    r"(?![-.])"
    r"[a-z0-9-]{1,63}(?:\.[a-z0-9-]{1,63})*\.[a-z]{2,63}"
    r"$"
)


def _normalize_domain(domain: str) -> str:
    """Lowercase and strip a domain; accept a URL by taking its host.

    Raises ValueError for empty input or anything that is not a plain hostname,
    so a bad target fails fast instead of resolving to loopback addresses.
    """
    d = (domain or "").strip()
    if not d:
        raise ValueError("empty domain")
    if "://" in d or "/" in d:
        d = urlparse(d if "://" in d else f"//{d}").hostname or ""
    d = d.lower().rstrip(".")
    if not _HOST_RE.fullmatch(d):
        raise ValueError(f"not a hostname: {domain!r}")
    return d


async def hunt(
    domain: str,
    max_hosts: int = 20,
    budget_s: float = 45.0,
    concurrency: int = 4,
) -> dict[str, Any]:
    """Hunt origin-like hosts for ``domain``.

    Parameters
    ----------
    domain:
        Target domain (apex is probed separately and reported under "apex").
    max_hosts:
        Maximum number of crt.sh hosts to probe; the rest go to "skipped".
    budget_s:
        Wall-clock time budget in seconds; unprobed hosts go to "skipped".
    concurrency:
        Max concurrent host probes.
    """
    domain = _normalize_domain(domain)
    t0 = time.monotonic()
    deadline = t0 + max(0.0, float(budget_s))

    def remaining() -> float:
        return max(0.0, deadline - time.monotonic())

    gaps: list[str] = []

    # Apex block: the domain itself, probed first.
    apex: dict[str, Any] = {"ips": [], "favicon_mmh3": None, "cert": None}
    t = remaining()
    apex["ips"] = await _resolve(domain, min(8.0, t)) if t > 0 else []
    if not apex["ips"]:
        gaps.append(f"dns {domain}: unresolved")

    t = remaining()
    if t > 0:
        try:
            fav = await asyncio.wait_for(
                _favicon_fingerprint(f"https://{domain}{_FAVICON_PATH}"), min(15.0, t)
            )
        except Exception as exc:
            fav = {"error": f"{type(exc).__name__}: {exc}"}
        if "error" in fav:
            gaps.append(f"favicon {domain}: {fav['error']}")
        else:
            apex["favicon_mmh3"] = fav.get("mmh3")

    t = remaining()
    if t > 0:
        try:
            cert = await asyncio.wait_for(_cert_fingerprint(domain), min(15.0, t))
        except Exception as exc:
            cert = {"error": f"{type(exc).__name__}: {exc}"}
        if "error" in cert:
            gaps.append(f"cert {domain}: {cert['error']}")
        else:
            apex["cert"] = _apex_cert(cert)

    # Host list: crt.sh subdomains, deduped, www handled, capped.
    # crt.sh is frequently 502/timeout; retry once, then fall back to the apex
    # certificate's SANs plus the usual suspects so the hunt still produces work.
    crtsh: dict[str, Any] = {}
    for attempt in (1, 2):
        t = remaining()
        if t <= 0:
            break
        try:
            crtsh = await asyncio.wait_for(
                _crtsh_subdomains(domain, limit=max_hosts), min(remaining(), 25.0)
            )
        except Exception as exc:
            crtsh = {"error": f"{type(exc).__name__}: {exc}"}
        if "error" not in crtsh:
            break
        if attempt == 1 and remaining() > 5:
            await asyncio.sleep(3)

    hosts: list[str] = []
    degraded = False
    if "error" not in crtsh:
        hosts = list(crtsh.get("subdomains") or [])
        www = f"www.{domain}"
        if www not in hosts:
            hosts.append(www)
    else:
        degraded = True
        gaps.append(f"crt.sh: {crtsh['error']} (falling back to certificate SANs and common hostnames)")
        for san in (apex["cert"] or {}).get("sans") or []:
            name = str(san).lower().strip("*.")
            if name.endswith("." + domain) or name == domain:
                hosts.append(name)
        for label in _COMMON_HOSTS:
            hosts.append(f"{label}.{domain}")
        # dedupe, preserve order
        seen: set[str] = set()
        hosts = [h for h in hosts if h not in seen and not seen.add(h)]

    skipped = hosts[max_hosts:]
    hosts = hosts[:max_hosts]
    if skipped:
        gaps.append(f"max_hosts cap skipped {len(skipped)} hosts")

    # Probe hosts concurrently, capped by concurrency and the time budget.
    sem = asyncio.Semaphore(max(1, int(concurrency)))
    results = await asyncio.gather(
        *[_probe_host(host, deadline, sem, gaps) for host in hosts]
    )

    candidates: list[dict[str, Any]] = []
    for res in results:
        if res.get("skipped_budget"):
            skipped.append(res["host"])
            gaps.append(f"budget exhausted before {res['host']}")
            continue
        cand: dict[str, Any] = {
            "host": res["host"],
            "ips": res["ips"],
            "favicon_mmh3": res.get("favicon_mmh3"),
            "cert": res.get("cert"),
            "cdn": bool(res.get("cdn")),
            "cdn_name": res.get("cdn_name"),
            "score": 0,
            "reasons": [],
        }
        candidates.append(cand)

    # Truncate gaps so one pathological host cannot dominate the report.
    if len(gaps) > _MAX_GAPS:
        total = len(gaps)
        gaps = gaps[:_MAX_GAPS]
        gaps.append(f"... ({total} gaps found, {len(gaps)} shown)")

    for cand in candidates:
        score, reasons = _score_candidate(cand, apex)
        cand["score"] = score
        cand["reasons"] = reasons

    return {
        "domain": domain,
        "apex": apex,
        "candidates": candidates,
        "clusters": _clusters(candidates),
        "checked": len(candidates) + (1 if (apex["ips"] or apex["cert"]) else 0),
        "degraded": degraded,
        "skipped": skipped,
        "gaps": gaps,
        "source": _SOURCE,
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
