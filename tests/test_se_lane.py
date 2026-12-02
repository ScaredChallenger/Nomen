"""Lane C assertions (offline, deterministic). Run:

    PYTHONPATH= py -3.12 tests/test_se_lane.py
"""
import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fingerprint.scoring import trust_score
from fingerprint.sources import email_patterns
from fingerprint.sources.email_patterns import patterns, propose

failures = []


def check(label, cond, detail=""):
    if cond:
        print(f"ok   {label}")
    else:
        print(f"FAIL {label} {detail}")
        failures.append(label)


# --- patterns: ranking, dedup, cap ---
expected = [
    "ada.lovelace@example.com",
    "adalovelace@example.com",
    "alovelace@example.com",
    "adal@example.com",
    "a.lovelace@example.com",
    "lovelace.ada@example.com",
    "ada_lovelace@example.com",
    "lovelaceada@example.com",
    "l.ada@example.com",
    "ada@example.com",
    "lovelace@example.com",
    "lovelacea@example.com",
]
got = patterns("Ada", "Lovelace", "example.com")
check("patterns ranking ada/lovelace", got == expected, got)
check("patterns max 12", len(got) <= 12, len(got))
check("patterns deduped", len(got) == len(set(got)), got)
check("patterns lowercased", all(a == a.lower() for a in got), got)
check("patterns accents stripped", "jose.garcia@example.com" in patterns("José", "García", "example.com"), patterns("José", "García", "example.com"))
check("patterns empty first", patterns("", "Lovelace", "example.com") == [], patterns("", "Lovelace", "example.com"))
check("patterns empty domain", patterns("Ada", "Lovelace", "") == [], patterns("Ada", "Lovelace", ""))
# identical first/last collapses duplicates
d = patterns("John", "John", "example.com")
check("patterns identical name deduped", len(d) == len(set(d)) and len(d) < 12, d)


# --- domain_profile: monkeypatched DNS + SMTP, fully offline ---
async def fake_mx(domain):
    return ["aspmx.l.google.com"]


async def fake_probe_likely(mx_host, domain):
    return {"catch_all": "likely", "verify_supported": True, "error": None}


async def fake_probe_unlikely(mx_host, domain):
    return {"catch_all": "unlikely", "verify_supported": True, "error": None}


async def fake_probe_down(mx_host, domain):
    return {"catch_all": "unknown", "verify_supported": False, "error": "TimeoutError"}


async def _domain_tests():
    email_patterns._mx_records = fake_mx

    email_patterns._smtp_catch_all = fake_probe_likely
    p = await email_patterns.domain_profile("example.com")
    check("profile provider google", p["provider"] == "google", p["provider"])
    check("profile catch_all likely", p["catch_all"] == "likely", p["catch_all"])
    check("profile verify_supported true", p["verify_supported"] is True, p["verify_supported"])
    check("profile shape fields", set(p) >= {"mx", "provider", "catch_all", "verify_supported", "gaps", "source", "fetched_at"}, p)

    email_patterns._smtp_catch_all = fake_probe_unlikely
    p = await email_patterns.domain_profile("example.com")
    check("profile catch_all unlikely", p["catch_all"] == "unlikely", p)

    email_patterns._smtp_catch_all = fake_probe_down
    p = await email_patterns.domain_profile("example.com")
    check("profile catch_all unknown on down smtp", p["catch_all"] == "unknown", p["catch_all"])
    check("profile verify_supported false on down smtp", p["verify_supported"] is False, p["verify_supported"])
    check("profile gaps non-empty on down smtp", len(p["gaps"]) > 0, p["gaps"])

    async def fake_mx_none(domain):
        return []

    email_patterns._mx_records = fake_mx_none
    p = await email_patterns.domain_profile("example.invalid")
    check("profile no mx -> unknown provider", p["provider"] == "unknown", p["provider"])
    check("profile no mx -> unknown catch_all", p["catch_all"] == "unknown", p["catch_all"])
    check("profile no mx -> gap recorded", "no MX records published" in p["gaps"], p["gaps"])

    # propose shape
    r = await email_patterns.propose("Ada", "Lovelace", "example.com")
    check("propose verified False", r["verified"] is False, r["verified"])
    check("propose note present", "candidates" in r["note"], r["note"])
    check("propose patterns ranked", [p["address"] for p in r["patterns"]] == expected[: len(r["patterns"])], r["patterns"])
    check("propose ranks start at 1", [p["rank"] for p in r["patterns"]] == list(range(1, len(r["patterns"]) + 1)), r["patterns"])
    check("propose domain embedded", isinstance(r["domain"], dict), r["domain"])


asyncio.run(_domain_tests())


# --- trust_score ---
full_profile = {
    "login": "ada",
    "name": "Ada Lovelace",
    "created_at": "2010-01-01T00:00:00Z",
    "has_avatar": True,
    "bio": "Analyst. Loves computing and history." * 3,
    "followers": 250,
    "blog": "https://example.com",
    "twitter_username": "adalovelace",
    "company": "Example Ltd",
    "location": "London",
    "email": "ada@example.com",
}
res = trust_score(full_profile)
check("score full profile likely_real", res["verdict"] == "likely_real", res)
check("score within 0-100", 0 <= res["score"] <= 100, res["score"])
check("signals shape", set(res["signals"]) == {"account_age_days", "has_avatar", "bio_len", "followers", "cross_platform"}, res["signals"])
check("reasoning non-empty strings", all(isinstance(s, str) and s for s in res["reasoning"]), res["reasoning"])

empty = trust_score({})
check("empty profile likely_sockpuppet", empty["verdict"] == "likely_sockpuppet", empty)
check("empty score low", empty["score"] < 40, empty["score"])
check("empty signals zeros", empty["signals"]["account_age_days"] is None and empty["signals"]["followers"] == 0 and empty["signals"]["cross_platform"] == 0, empty["signals"])

mixed = trust_score({"name": "Ada", "created_at": "2024-01-01T00:00:00Z", "followers": 3})
check("mixed band", mixed["verdict"] == "mixed" or mixed["verdict"] == "likely_sockpuppet", mixed["verdict"])

# created_at without Z
zless = trust_score({"created_at": "2010-01-01T00:00:00", "name": "Ada Lovelace", "has_avatar": True})
check("zless timestamp parsed", zless["signals"]["account_age_days"] is not None and zless["signals"]["account_age_days"] > 1000, zless["signals"])

# never raises on garbage
garbage = trust_score({"created_at": "not-a-date", "followers": "many"})
check("garbage input no crash", "score" in garbage and "verdict" in garbage, garbage)

print()
print("FAILED:", failures if failures else "none")
sys.exit(1 if failures else 0)
