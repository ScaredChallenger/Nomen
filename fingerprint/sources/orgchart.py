"""Probable staff for a domain: PGP keys by domain plus GitHub org members.

Combines pgp.by_domain (name, emails, key ids) with github_people.org_members
(handle, profile fields). Entries are merged on a case-insensitive name match.
Every entry keeps a sources list, so no person is invented without evidence.

Accuracy limits: the merge is by name only, so same-name collisions cannot be
disambiguated; role_hint is a heuristic from bio / company / UID comment, not a
verified HR role.
"""

from __future__ import annotations

from typing import Any

import fingerprint.sources.github_people as gh
import fingerprint.sources.pgp as pgp


def _stamp() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _uid_name(uid: str) -> str:
    cut = len(uid)
    for ch in ("<", "("):
        i = uid.find(ch)
        if i != -1:
            cut = min(cut, i)
    return uid[:cut].strip() or uid.strip()


def _role_hint(texts: list[str]) -> str:
    blob = " ".join(t or "" for t in texts).lower()
    if any(k in blob for k in ("founder", "co-founder", "cofounder")):
        return "founder"
    if any(k in blob for k in ("security", "infosec", "appsec")):
        return "security"
    if any(k in blob for k in ("engineer", "developer", "devops", "sre", "cto")):
        return "engineering"
    return "unknown"


async def build(domain: str, github_org: str | None = None) -> dict:
    """Probable staff for a domain.
    Shape: {people: [{name,handle,role_hint,emails,sources}], count, gaps, source, fetched_at}."""
    domain = (domain or "").strip()
    people: list[dict[str, Any]] = []
    gaps: list[str] = []

    pgp_result = await pgp.by_domain(domain, limit=50) if domain else {"error": "empty_domain"}
    pgp_source = pgp_result.get("source", "pks")
    if "error" in pgp_result:
        gaps.append(f"pgp: {pgp_result['error']}")
    else:
        for uid in pgp_result.get("uids", []):
            key_id = uid.get("key_id", "")
            people.append(
                {
                    "name": _uid_name(uid["uid"]),
                    "handle": None,
                    "role_hint": _role_hint([uid["uid"]]),
                    "emails": list(uid.get("emails", [])),
                    "sources": [
                        f"{pgp_source}?op=get&search=0x{key_id}"
                    ]
                    if key_id
                    else [pgp_source],
                }
            )
        if not people:
            gaps.append("pgp: no uids for domain")

    if github_org:
        members = await gh.org_members(github_org, limit=50)
        if "error" in members:
            gaps.append(f"github: {members['error']}")
        else:
            for u in members.get("users", []):
                name = u.get("name") or u.get("login")
                key = name.casefold() if name else None
                target = None
                if key:
                    target = next(
                        (
                            p
                            for p in people
                            if p["name"] and p["name"].casefold() == key
                        ),
                        None,
                    )
                entry = {
                    "name": name,
                    "handle": u.get("login"),
                    "role_hint": _role_hint(
                        [u.get("company") or "", u.get("location") or ""]
                    ),
                    "emails": [u["email"]] if u.get("email") else [],
                    "sources": [u.get("html_url") or f"https://github.com/{u.get('login')}"],
                }
                if target is None:
                    people.append(entry)
                else:
                    target["handle"] = target["handle"] or u.get("login")
                    if target["role_hint"] == "unknown":
                        target["role_hint"] = entry["role_hint"]
                    src = entry["sources"][0]
                    if src not in target["sources"]:
                        target["sources"].append(src)
                    for e in entry["emails"]:
                        if e not in target["emails"]:
                            target["emails"].append(e)

    return {
        "people": people,
        "count": len(people),
        "gaps": gaps,
        "source": f"pgp:{domain}" + (f"+github:{github_org}" if github_org else ""),
        "fetched_at": _stamp(),
    }
