"""Assert-based checks for Lane E provenance surfacing (fingerprint/evidence.py).

Run: PYTHONPATH= py -3.12 tests/test_evidence.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fingerprint.evidence import (  # noqa: E402
    SOURCE_CONFIDENCE,
    attach_to_bundle,
    mark_stale,
    stamp_result,
    summarise,
)

failures = []


def check(label, cond, detail=""):
    if cond:
        print(f"ok   {label}")
    else:
        print(f"FAIL {label} {detail}")
        failures.append(label)


# --- confidence table ----------------------------------------------------
check("domain_data is high", SOURCE_CONFIDENCE.get("domain_data") == "high")
check("address is high", SOURCE_CONFIDENCE.get("address") == "high")
check("ip_lookup is medium", SOURCE_CONFIDENCE.get("ip_lookup") == "medium")
check("spotify is medium", SOURCE_CONFIDENCE.get("spotify") == "medium")
check("microsoft is medium", SOURCE_CONFIDENCE.get("microsoft") == "medium")
check("email aggregate is medium", SOURCE_CONFIDENCE.get("email") == "medium")
check("people is low", SOURCE_CONFIDENCE.get("people") == "low")
check("twitter_email is low", SOURCE_CONFIDENCE.get("twitter_email") == "low")
weird = stamp_result(
    {"platform_id": "weird", "platform_name": "Weird",
     "profile": {"guess": "x"}},
    fetched_at="2026-01-01T00:00:00+00:00",
)
check("unknown platform falls back to medium confidence",
      weird["_provenance"]["guess"]["confidence"] == "medium",
      weird["_provenance"])
check("unknown platform uses default 30-day window",
      weird["_provenance"]["guess"]["stale_after"] == "2026-01-31T00:00:00+00:00")

# --- synthetic result: stamp covers profile + extra + profile_url -------
result = {
    "platform_id": "github",
    "platform_name": "GitHub",
    "exists": True,
    "profile_url": "https://github.com/monalisa",
    "profile": {
        "username": "monalisa",
        "display_name": "Mona Lisa",
        "bio": "engineer",
        "followers_count": 42,
        "extra": {
            "emails": ["mona@example.com", "m@example.com"],
            "teams": ["core"],
            "meta": {"nested": "dict"},
        },
    },
}
stamped = stamp_result(result, fetched_at="2026-01-01T00:00:00+00:00")

check("stamp returns a copy (input untouched)", "_provenance" not in result)
prov = stamped["_provenance"]
check("profile scalars stamped",
      {"username", "display_name", "bio", "followers_count"} <= set(prov), set(prov))
check("profile_url stamped", "profile_url" in prov)
check("nested extra stamped at parent key, not exploded",
      {"extra.emails", "extra.teams", "extra.meta"} <= set(prov), set(prov))
check("no explosion of nested dict/list inside extra",
      all(not k.startswith("extra.meta.") for k in prov), set(prov))
check("no extra root key stamped", "extra" not in prov)
for field, rcpt in prov.items():
    check(f"receipt fields for {field}",
          set(rcpt) == {"source", "confidence", "fetched_at", "stale_after"}, rcpt)
    check(f"source is platform_id for {field}", rcpt["source"] == "github", rcpt)
    check(f"confidence medium for github ({field})", rcpt["confidence"] == "medium", rcpt)
    check(f"fetched_at echoed for {field}", rcpt["fetched_at"] == "2026-01-01T00:00:00+00:00", rcpt)
    check(f"stale_after is fetched_at + 30d for {field}",
          rcpt["stale_after"] == "2026-01-31T00:00:00+00:00", rcpt)

# --- error result -------------------------------------------------------
err = stamp_result(
    {"platform_id": "reddit", "platform_name": "Reddit", "exists": False,
     "error": "rate_limited"},
    fetched_at="2026-02-01T00:00:00+00:00",
)
check("error field stamped", "error" in err["_provenance"])
check("error receipt confidence medium (reddit default)",
      err["_provenance"]["error"]["confidence"] == "medium")

# --- per-platform confidence and windows --------------------------------
ip = stamp_result(
    {"platform_id": "ip_lookup", "platform_name": "IP lookup",
     "profile": {"country": "US"}, "profile_url": "https://ip.example/1.1.1.1"},
    fetched_at="2026-01-01T00:00:00+00:00",
)
check("ip_lookup medium", ip["_provenance"]["country"]["confidence"] == "medium")
check("ip_lookup 7-day window",
      ip["_provenance"]["country"]["stale_after"] == "2026-01-08T00:00:00+00:00")

whois = stamp_result(
    {"platform_id": "domain_data", "platform_name": "Domain data",
     "profile": {"registrar": "Example"}},
    fetched_at="2026-01-01T00:00:00+00:00",
)
check("domain_data high", whois["_provenance"]["registrar"]["confidence"] == "high")
check("domain_data 365-day window",
      whois["_provenance"]["registrar"]["stale_after"] == "2027-01-01T00:00:00+00:00")

# --- mark_stale ----------------------------------------------------------
stale_payload = mark_stale(stamped, now="2026-02-01T00:00:00+00:00")
check("mark_stale adds _stale", "_stale" in stale_payload)
check("old fields marked stale",
      set(stale_payload["_stale"]) == set(prov), stale_payload["_stale"])
check("mark_stale does not mutate input", "_stale" not in stamped)
fresh = mark_stale(stamped, now="2026-01-02T00:00:00+00:00")
check("fresh fields not stale", fresh["_stale"] == [], fresh["_stale"])

# --- summarise -----------------------------------------------------------
results = [
    stamp_result({"platform_id": "github", "platform_name": "GitHub",
                  "profile": {"username": "a", "bio": "x"}},
                 fetched_at="2099-01-01T00:00:00+00:00"),
    stamp_result({"platform_id": "ip_lookup", "platform_name": "IP lookup",
                  "profile": {"country": "US"}},
                 fetched_at="2099-01-01T00:00:00+00:00"),
]
summary = summarise(results)
check("summarise fields count", summary["fields"] == 3, summary)
check("summarise by_confidence",
      summary["by_confidence"] == {"medium": 3}, summary)
check("summarise stale count (all fresh)", summary["stale"] == 0, summary)
check("summarise sources shape",
      summary["sources"] == [
          {"source": "github", "fields": 2, "confidence": "medium"},
          {"source": "ip_lookup", "fields": 1, "confidence": "medium"},
      ], summary)
old_results = [
    stamp_result({"platform_id": "github", "platform_name": "GitHub",
                  "profile": {"username": "a"}},
                 fetched_at="2020-01-01T00:00:00+00:00"),
]
stale_summary = summarise(old_results)
check("summarise counts stale fields", stale_summary["stale"] == 1, stale_summary)

# --- attach_to_bundle ----------------------------------------------------
bundle = attach_to_bundle([result, err, {"platform_id": "people", "platform_name": "People"}])
check("attach_to_bundle same length", len(bundle) == 3, len(bundle))
check("every bundle entity stamped",
      all("_provenance" in e for e in bundle))
check("bundle entities are copies",
      bundle[0] is not result and "_provenance" not in result)

print()
print("FAILED:", failures if failures else "none")
sys.exit(1 if failures else 0)
