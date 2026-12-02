"""Assert + check smoke tests for Lane A identity bridges.

Run: PYTHONPATH= py -3.12 tests/test_identity_lane.py
Network is optional: every source fails soft, so offline runs still exit 0.
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fingerprint.sources.github_people import (  # noqa: E402
    commit_emails,
    org_members,
    search_name,
)
from fingerprint.sources.orgchart import _role_hint, build  # noqa: E402
from fingerprint.sources.pgp import by_domain, by_name  # noqa: E402

failures = []


def check(label, cond, detail=""):
    if cond:
        print(f"ok   {label}")
    else:
        print(f"FAIL {label} {detail}")
        failures.append(label)


# --- deterministic logic (asserts) ---
assert _role_hint(["Grace Hopper (Founder)"]) == "founder"
assert _role_hint(["Security engineer"]) == "security"
assert _role_hint(["software developer"]) == "engineering"
assert _role_hint(["artist"]) == "unknown"
print("ok   role_hint asserts")


async def main() -> None:
    # --- pgp.by_name: live name with real keys ---
    r = await by_name("Werner Koch")
    if "error" in r:
        check("pgp.by_name error shape", isinstance(r["error"], str) and "source" in r, r)
    else:
        check(
            "pgp.by_name shape",
            {"uids", "emails", "source", "fetched_at"} <= set(r),
            r,
        )
        if r["uids"]:
            u = r["uids"][0]
            check("pgp uid fields", {"uid", "emails", "key_id", "source"} <= set(u), u)
            print("pgp.by_name sample:", u)
        else:
            print("pgp.by_name: no uids returned")

    # --- pgp.by_domain: live domain with real keys ---
    r = await by_domain("gnupg.org")
    if "error" in r:
        check("pgp.by_domain error shape", isinstance(r["error"], str) and "source" in r, r)
    else:
        check(
            "pgp.by_domain shape",
            {"uids", "emails", "source", "fetched_at"} <= set(r),
            r,
        )
        if r["uids"]:
            print("pgp.by_domain sample:", r["uids"][0], "emails:", r["emails"][:5])
        else:
            print("pgp.by_domain: no uids")

    # --- pgp limit clamp ---
    r = await by_name("Qwertyuiop NoSuch Person", limit=1)
    check("pgp.by_name limit clamp returns dict", isinstance(r, dict), r)

    # --- github.search_name ---
    r = await search_name("Linus Torvalds")
    if "error" in r:
        check("github.search_name error shape", isinstance(r["error"], str), r)
    else:
        check(
            "github.search_name shape",
            {"users", "source", "fetched_at"} <= set(r),
            r,
        )
        if r["users"]:
            u = r["users"][0]
            check(
                "github user fields",
                {"login", "name", "company", "location", "blog", "email", "created_at", "html_url"}
                <= set(u),
                u,
            )
            print("github.search_name sample:", u)
        else:
            print("github.search_name: no users")

    # --- github.org_members ---
    r = await org_members("cloudflare", limit=3)
    if "error" in r:
        check("github.org_members error shape", isinstance(r["error"], str), r)
    else:
        check("github.org_members shape", "users" in r and len(r["users"]) <= 3, r)
        if r["users"]:
            print("github.org_members sample:", r["users"][0])

    # --- github.commit_emails ---
    r = await commit_emails("torvalds", limit=5)
    check(
        "github.commit_emails shape",
        "emails" in r and isinstance(r["emails"], list),
        r,
    )
    if "error" in r:
        print("github.commit_emails error:", r["error"])
    else:
        print("github.commit_emails:", r["emails"])

    # --- orgchart.build ---
    r = await build("gnupg.org")
    check(
        "orgchart.build shape",
        {"people", "count", "gaps", "source", "fetched_at"} <= set(r),
        r,
    )
    check("orgchart.count matches people", r["count"] == len(r["people"]), r)
    for p in r["people"]:
        check(
            "orgchart person fields",
            {"name", "handle", "role_hint", "emails", "sources"} <= set(p),
            p,
        )
        check(
            "orgchart person has sources",
            isinstance(p.get("sources"), list) and len(p["sources"]) > 0,
            p,
        )
    print(
        "orgchart.build:",
        {"count": r["count"], "gaps": r["gaps"], "sample": r["people"][0] if r["people"] else None},
    )

    # --- orgchart degraded (no network dependency for shape) ---
    r = await build("example.invalid", github_org="no-such-org-zzz-999")
    check("orgchart degraded shape", {"people", "count", "gaps", "source", "fetched_at"} <= set(r), r)
    check("orgchart.count matches people", r["count"] == len(r["people"]), r)

    print()
    print("FAILED:", failures if failures else "none")
    sys.exit(1 if failures else 0)


asyncio.run(main())
