"""crt.sh certificate transparency log queries.

GET https://crt.sh/?q=%.{domain}&output=json, return the distinct subject
names that are subdomains of the target domain. crt.sh is slow: one request,
25 s timeout, results capped at ``limit`` and ``truncated`` set when the cap
binds. DNS/HTTP only, fail soft — network problems yield an ``error`` key,
nothing is raised.
"""
from __future__ import annotations

import httpx

_SOURCE = "crt.sh"
_UA = "Nomen/0.1 (self-hosted identity intelligence)"
_TIMEOUT = 25.0


def _normalise(name: str, domain: str) -> str | None:
    """Return a lowercased subdomain of *domain*, or None if it does not belong."""
    name = name.strip().lower().strip(".")
    if name.startswith("*."):
        name = name[2:]
    if name == domain or not name:
        return None
    return name if name.endswith("." + domain) else None


async def subdomains(domain: str, limit: int = 300) -> dict:
    """Subdomains of *domain* seen in crt.sh certificate records.

    Returns {"subdomains", "certificates", "source", "truncated"} plus
    "error" when the upstream fails or the payload is unexpected.
    """
    domain = domain.strip().lower().strip(".")
    url = f"https://crt.sh/?q=%25.{domain}&output=json"
    out = {"subdomains": [], "certificates": 0, "source": _SOURCE,
           "truncated": False}
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(_TIMEOUT, connect=10.0),
                                     headers={"User-Agent": _UA}) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            records = resp.json()
    except Exception as exc:
        out["error"] = f"{type(exc).__name__}: {exc}"
        return out
    if not isinstance(records, list):
        out["error"] = f"unexpected crt.sh payload type: {type(records).__name__}"
        return out
    out["certificates"] = len(records)
    seen: set[str] = set()
    found: list[str] = []
    truncated = False
    for rec in records:
        if not isinstance(rec, dict):
            continue
        raw = rec.get("common_name") or rec.get("name_value") or ""
        for entry in str(raw).splitlines():
            norm = _normalise(entry, domain)
            if norm is None or norm in seen:
                continue
            seen.add(norm)
            found.append(norm)
            if len(found) >= limit:
                truncated = True
                break
        if truncated:
            break
    out["subdomains"] = sorted(found)
    out["truncated"] = truncated
    return out
