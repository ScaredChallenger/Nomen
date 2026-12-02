"""Assert-based checks for fingerprint/origin.py. Fully offline.

Run: PYTHONPATH= py -3.12 tests/test_origin.py
"""
from __future__ import annotations

import asyncio
import inspect
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fingerprint import origin  # noqa: E402

failures: list[str] = []


def check(label: str, cond: bool, detail: str = "") -> None:
    if cond:
        print(f"ok   {label}")
    else:
        print(f"FAIL {label} {detail}")
        failures.append(label)


# ---------- pure helpers ----------

check(
    "hunt signature",
    list(inspect.signature(origin.hunt).parameters) == ["domain", "max_hosts", "budget_s", "concurrency"]
    and inspect.signature(origin.hunt).parameters["max_hosts"].default == 20
    and inspect.signature(origin.hunt).parameters["budget_s"].default == 45.0
    and inspect.signature(origin.hunt).parameters["concurrency"].default == 4,
    str(inspect.signature(origin.hunt)),
)

check("cdn cloudflare host", origin.cdn_family("www.example.cloudflare.com") == (True, "cloudflare"))
check("cdn akamai ptr", origin.cdn_family("example.com", ["a-123.akamaiedge.net"]) == (True, "akamai"))
check("cdn azure ptr", origin.cdn_family("example.com", ["vm.centralus.cloudapp.azure.com"]) == (True, "azure"))
check("cdn unknown", origin.cdn_family("example.com", ["ec2-1-2-3-4.compute-1.amazonaws.com"]) == (False, None))
check("cdn empty", origin.cdn_family("example.com") == (False, None))

check("ip24 ipv4", origin.ip24_prefix("1.2.3.4") == "1.2.3")
check("ip24 ipv6", origin.ip24_prefix("2001:db8::1") is None)
check("ip24 garbage", origin.ip24_prefix("not.an.ip") is None)

apex = {"ips": ["1.2.3.10", "1.2.3.11"], "favicon_mmh3": 42, "cert": {"sha256": "c", "serial": "S1", "cn": "apex.local", "issuer": "CA", "sans": []}}
same = {"host": "a.local", "ips": ["1.2.3.20"], "favicon_mmh3": 42, "cert": {"sha256": "x", "serial": "S1", "cn": "other.local", "issuer": "CA"}, "cdn": False, "cdn_name": None, "score": 0, "reasons": []}
score, reasons = origin._score_candidate(same, apex)
check("score full house", score == 11, str(score))
check("score reasons count", len(reasons) == 5, str(reasons))
check("score reasons text", all("(+3)" in r or "(+2)" in r or "(+1)" in r for r in reasons), str(reasons))

cdn_cand = dict(same, host="b.local", cdn=True, cdn_name="cloudflare")
score2, _ = origin._score_candidate(cdn_cand, apex)
check("score cdn loses two", score2 == 9, str(score2))

noserial = dict(same, host="c.local", cert={"sha256": "x", "serial": "S9", "cn": "other.local", "issuer": "CA"})
score3, _ = origin._score_candidate(noserial, apex)
check("score serial mismatch", score3 == 8, str(score3))

noapex = dict(same, host="d.local", ips=["9.9.9.9"])
apex_none = {"ips": [], "favicon_mmh3": None, "cert": None}
score4, reasons4 = origin._score_candidate(noapex, apex_none)
check("score empty apex", score4 == 2 and reasons4 == ["not behind a CDN (+2)"], f"{score4} {reasons4}")

cands = [
    {"host": "a.local", "ips": ["1.2.3.1"], "favicon_mmh3": 7, "cert": {"serial": "S1"}, "cdn": False, "cdn_name": None},
    {"host": "b.local", "ips": ["1.2.3.2"], "favicon_mmh3": 7, "cert": {"serial": "S2"}, "cdn": False, "cdn_name": None},
    {"host": "c.local", "ips": ["1.2.3.3"], "favicon_mmh3": 8, "cert": {"serial": "S1"}, "cdn": False, "cdn_name": None},
    {"host": "d.local", "ips": ["1.2.3.4"], "favicon_mmh3": 9, "cert": {"serial": "S3"}, "cdn": False, "cdn_name": None},
]
clusters = origin._clusters(cands)
keys = {(c["key"], c["value"], tuple(c["hosts"])) for c in clusters}
check(
    "clusters shape",
    all(set(c) == {"key", "value", "hosts"} for c in clusters) and len(clusters) == 3,
    str(clusters),
)
check("clusters favicon", ("favicon:7", "7", ("a.local", "b.local")) in keys, str(keys))
check("clusters cert", ("cert:S1", "S1", ("a.local", "c.local")) in keys, str(keys))
check("clusters ip24", ("ip24:1.2.3", "1.2.3", ("a.local", "b.local", "c.local", "d.local")) in keys, str(keys))

# ---------- hunt with monkeypatched sources (offline) ----------

RESOLVE_TABLE = {
    "t.local": ["1.2.3.10"],
    "www.t.local": ["1.2.3.11"],
    "s0.t.local": ["1.2.3.12"],
    "s1.t.local": ["1.2.3.13"],
    "s2.t.local": ["1.2.3.14"],
    "s3.t.local": ["1.2.3.15"],
    "s4.t.local": ["1.2.3.16"],
}


async def fake_crtsh(domain, limit=300):
    return {"subdomains": [f"s{i}.{domain}" for i in range(6)], "certificates": 6, "source": "crt.sh", "truncated": False}


async def fake_favicon(target):
    return {"url": target, "sha256": "x", "mmh3": 7}


async def fake_ptr(ip, timeout=10.0):
    return None


async def fake_cert(host, port=443):
    return {"host": host, "port": port, "sha256": "c", "serial": "S1", "cn": f"cn.{host}", "issuer": "CA", "sans": []}


async def fake_resolve(host, timeout=10.0):
    return list(RESOLVE_TABLE.get(host, []))


origin._crtsh_subdomains = fake_crtsh
origin._favicon_fingerprint = fake_favicon
origin._cert_fingerprint = fake_cert
origin._resolve = fake_resolve
origin._ptr_name = fake_ptr


async def run_monkeypatched():
    return await origin.hunt("t.local", max_hosts=4, budget_s=10.0, concurrency=2)


out = asyncio.run(run_monkeypatched())
check("hunt keys",
      {"domain", "apex", "candidates", "clusters", "checked", "skipped", "gaps", "source", "fetched_at"} <= set(out)
      and set(out) <= {"domain", "apex", "candidates", "clusters", "checked", "skipped", "gaps", "source", "fetched_at", "degraded"},
      str(set(out)))
check("hunt source", out["source"] == "crt.sh+favicon+tls")
check("hunt apex keys", set(out["apex"]) == {"ips", "favicon_mmh3", "cert"}, str(out["apex"]))
check("hunt apex cert keys", set(out["apex"]["cert"]) == {"sha256", "serial", "cn", "issuer", "sans"}, str(out["apex"]["cert"]))
# checked counts the apex plus every candidate host actually probed
check("hunt checked", out["checked"] == 5, str(out["checked"]))
check("hunt skipped count (cap)", len(out["skipped"]) == 3, str(out["skipped"]))
for cand in out["candidates"]:
    check(f"candidate keys {cand['host']}", set(cand) == {"host", "ips", "favicon_mmh3", "cert", "cdn", "cdn_name", "score", "reasons"}, str(cand))
    check(f"candidate cert keys {cand['host']}", set(cand["cert"]) == {"sha256", "serial", "cn", "issuer"}, str(cand["cert"]))
    check(f"candidate score {cand['host']}", cand["score"] == 11, f"{cand['score']} {cand['reasons']}")
    check(f"candidate reasons {cand['host']}", cand["reasons"] == ["favicon matches apex (+3)", "cert serial matches apex (+3)", "cert CN/issuer matches apex (+2)", "not behind a CDN (+2)", "shares /24 with apex IP (+1)"], str(cand["reasons"]))
check("hunt clusters", len(out["clusters"]) >= 1, str(out["clusters"]))
check("hunt fetched_at", out["fetched_at"].endswith("Z") is False and "+00:00" in out["fetched_at"], out["fetched_at"])


async def run_fail_soft():
    return await origin.hunt("does-not-exist.invalid", max_hosts=3, budget_s=6.0, concurrency=2)


out2 = asyncio.run(run_fail_soft())
check("fail soft returns dict", isinstance(out2, dict) and out2["source"] == "crt.sh+favicon+tls")
check("fail soft does not raise", True)

# crtsh error propagation
origin._crtsh_subdomains = lambda domain, limit=300: {"error": "boom", "source": "crt.sh", "truncated": False}


async def run_crtsh_error():
    return await origin.hunt("t.local", max_hosts=2, budget_s=10.0, concurrency=2)


out3 = asyncio.run(run_crtsh_error())
check("crtsh error -> gaps", any("crt.sh:" in g for g in out3["gaps"]), str(out3["gaps"]))
# crt.sh failure degrades the hunt instead of emptying it: the fallback host
# list (certificate SANs plus common names) is still probed, and the reason is
# reported so the operator knows the host list is not exhaustive
check("crtsh error -> degraded flag", out3.get("degraded") is True, str(out3.get("degraded")))
check("crtsh error -> fallback hosts still probed", len(out3["candidates"]) > 0, str(len(out3["candidates"])))

# restore real imports (not strictly needed, keeps module tidy)
from fingerprint.sources.crtsh import subdomains as real_crtsh  # noqa: E402
from fingerprint.sources.favicon import fingerprint as real_favicon  # noqa: E402
from fingerprint.sources.tls_cluster import cert_fingerprint as real_cert  # noqa: E402

origin._crtsh_subdomains = real_crtsh
origin._favicon_fingerprint = real_favicon
origin._cert_fingerprint = real_cert
origin._resolve = origin.__dict__.get("_resolve", fake_resolve)  # leave patched; end of test

# ---------- report ----------

print()
if failures:
    print(f"FAILED: {len(failures)} check(s): {failures}")
    sys.exit(1)
print(f"ALL OK: {len(failures)} failures")
sys.exit(0)
