"""Mail chain for a domain via DNS only: MX, SPF, DMARC, DKIM selector probes.

No SMTP, no connections to mail servers. Provider is guessed from MX hostnames.
Fail soft — every lookup is wrapped, missing records yield None or empty lists.
"""
from __future__ import annotations

import asyncio
import time

import dns.resolver

_SELECTORS = ("default", "selector1", "selector2", "dkim", "google", "k1", "k2", "mta")


async def _txt(name: str, timeout: float = 2.5) -> list[str]:
    try:
        answers = await asyncio.wait_for(
            asyncio.to_thread(dns.resolver.resolve, name, "TXT"), timeout
        )
        out = []
        for r in answers:
            for part in r.strings:
                out.append(part.decode("utf-8", "replace"))
        return out
    except Exception:
        return []


async def mail_chain(domain: str) -> dict:
    """MX, SPF, DMARC, DKIM hints for *domain*."""
    domain = domain.strip().lower().rstrip(".")
    gaps: list[str] = []
    out = {"domain": domain, "mx": [], "spf": None, "dmarc": None,
           "provider": "unknown", "dkim_found": [], "gaps": gaps}

    mx_raw: list[tuple[int, str]] = []
    try:
        answers = await asyncio.wait_for(
            asyncio.to_thread(dns.resolver.resolve, domain, "MX"), 3.0
        )
        mx_raw = sorted(((r.preference, str(r.exchange).rstrip(".")) for r in answers),
                        key=lambda t: t[0])
    except Exception:
        pass
    out["mx"] = [host for _, host in mx_raw]
    if not out["mx"]:
        gaps.append("no MX records")

    spf = None
    for txt in await _txt(domain):
        if txt.startswith("v=spf1"):
            spf = txt
            break
    out["spf"] = spf
    if spf is None:
        gaps.append("no SPF record")

    dmarc = None
    for txt in await _txt(f"_dmarc.{domain}"):
        if txt.startswith("v=DMARC1"):
            dmarc = txt
            break
    out["dmarc"] = dmarc
    if dmarc is None:
        gaps.append("no DMARC record")

    # Each selector miss can burn the full resolver timeout, and 8 selectors made
    # this endpoint take 20+ seconds. Hard budget, then stop and say so.
    dkim_deadline = time.monotonic() + 4.0
    for sel in _SELECTORS:
        if time.monotonic() >= dkim_deadline:
            gaps.append("dkim sweep stopped at the 4s budget")
            break
        for txt in await _txt(f"{sel}._domainkey.{domain}", 2.0):
            if "v=DKIM1" in txt:
                out["dkim_found"].append(sel)
                break
    if not out["dkim_found"]:
        gaps.append("no published DKIM selector found")

    joined = " ".join(out["mx"]).lower()
    if any(k in joined for k in ("google", "googlemail")):
        out["provider"] = "google"
    elif any(k in joined for k in ("outlook", "office365", "protection.outlook")):
        out["provider"] = "microsoft"
    return out
