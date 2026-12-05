"""Assert-based smoke checks for Lane B (infrastructure).

Run: PYTHONPATH= py -3.12 tests/test_infra_lane.py

Deterministic checks always run. Live calls against real targets are
best-effort: a network failure prints a skip line and does not fail the suite.
"""
from __future__ import annotations

import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

failures = []


def check(label, cond, detail=""):
    if cond:
        print(f"ok   {label}")
    else:
        print(f"FAIL {label} {detail}")
        failures.append(label)


# ---------- favicon: mmh3_32 (pure python, no mmh3 import in shipped code) ----------
from fingerprint.sources.favicon import fingerprint, mmh3_32, shodan_query  # noqa: E402

check("mmh3 empty is 0", mmh3_32(b"") == 0)
check("mmh3 returns int", isinstance(mmh3_32(b"abc"), int))
check("mmh3 deterministic", mmh3_32(b"hello world") == mmh3_32(b"hello world"))
check("mmh3 input sensitive",
      mmh3_32(b"foo") != mmh3_32(b"fooo"))
check("mmh3 within signed 32-bit",
      -2**31 <= mmh3_32(b"x" * 1000) <= 2**31 - 1)
check("shodan_query shape", shodan_query(-123456789) == "http.favicon.hash:-123456789")
check("shodan_query zero", shodan_query(0) == "http.favicon.hash:0")

# dev-only parity against the pip-installed reference (not a runtime dependency)
try:
    import mmh3  # type: ignore  # dev-only
    random.seed(7)
    data = [b"", b"\x00", b"\xff" * 4, b"a" * 17, b"github.com"]
    data += [random.randbytes(random.randint(0, 64)) for _ in range(50)]
    mismatches = [d for d in data if mmh3_32(d) != mmh3.hash(d)]
    check("mmh3 parity bit-for-bit (dev reference)", len(mismatches) == 0, mismatches)
except ImportError:
    print("skip   mmh3 parity (reference package not installed)")

# ---------- tls_cluster: similarity ----------
from fingerprint.sources.tls_cluster import cert_fingerprint, similarity  # noqa: E402

identical = {"sha256": "deadbeef", "cn": "example.com", "sans": ["a.com", "b.com"]}
check("similarity identical = 1.0", similarity(identical, dict(identical)) == 1.0)
check("similarity sha256 match = 1.0",
      similarity({"sha256": "x"}, {"sha256": "x", "cn": "z"}) == 1.0)
disj = {"sha256": "a", "cn": "a.com", "sans": ["a.com"]}
conj = {"sha256": "b", "cn": "z.com", "sans": ["q.com"]}
s = similarity(disj, conj)
check("similarity disjoint in 0..1", 0.0 <= s <= 1.0, s)
check("similarity disjoint = 0.0", s == 0.0, s)
overlap = {"sha256": "b", "cn": "a.com", "sans": ["a.com", "extra.com"]}
check("similarity partial overlap", 0.0 < similarity(disj, overlap) < 1.0,
      similarity(disj, overlap))

# ---------- crtsh: name normalisation ----------
from fingerprint.sources.crtsh import _normalise, subdomains  # noqa: E402

check("normalise plain", _normalise("www.github.com", "github.com") == "www.github.com")
check("normalise wildcard becomes bare domain -> excluded",
      _normalise("*.github.com", "github.com") is None)
check("normalise bare domain excluded", _normalise("github.com", "github.com") is None)
check("normalise foreign domain excluded",
      _normalise("www.google.com", "github.com") is None)
check("normalise case folded",
      _normalise("WWW.GitHub.COM", "github.com") == "www.github.com")

# ---------- netblock: invalid input ----------
import asyncio  # noqa: E402

from fingerprint.sources.netblock import neighbours  # noqa: E402


def asyncio_run(coro):
    return asyncio.run(coro)


bad_out = asyncio_run(neighbours("not-an-ip"))
check("neighbours invalid ip yields error", "error" in bad_out, bad_out)
check("neighbours invalid ip checked=0", bad_out.get("checked") == 0, bad_out)

# ---------- mail_dns: shape ----------
from fingerprint.sources.mail_dns import mail_chain  # noqa: E402

chain = asyncio_run(mail_chain("example.invalid"))
expected_keys = {"mx", "spf", "dmarc", "provider", "dkim_found", "gaps"}
check("mail_chain keys present", expected_keys <= set(chain), chain)
check("mail_chain provider vocabulary",
      chain["provider"] in ("google", "microsoft", "other", "unknown"), chain)
check("mail_chain lists are lists",
      isinstance(chain["mx"], list) and isinstance(chain["dkim_found"], list)
      and isinstance(chain["gaps"], list), chain)

# ---------- live calls (best effort) ----------
async def live():
    results = {}

    # crt.sh — slow source, 25 s timeout
    try:
        t0 = time.monotonic()
        r = await subdomains("github.com")
        results["crtsh"] = (r, time.monotonic() - t0)
    except Exception as exc:
        results["crtsh"] = ("ERROR", exc)

    # favicon
    try:
        t0 = time.monotonic()
        r = await fingerprint("https://github.com/favicon.ico")
        results["favicon"] = (r, time.monotonic() - t0)
    except Exception as exc:
        results["favicon"] = ("ERROR", exc)

    # tls cert
    try:
        t0 = time.monotonic()
        r = await cert_fingerprint("github.com")
        results["tls"] = (r, time.monotonic() - t0)
    except Exception as exc:
        results["tls"] = ("ERROR", exc)

    # netblock neighbours (bounded)
    try:
        t0 = time.monotonic()
        r = await neighbours("1.1.1.1", limit=8, budget_s=6.0)
        results["netblock"] = (r, time.monotonic() - t0)
    except Exception as exc:
        results["netblock"] = ("ERROR", exc)

    # mail chain
    try:
        t0 = time.monotonic()
        r = await mail_chain("cloudflare.com")
        results["mail"] = (r, time.monotonic() - t0)
    except Exception as exc:
        results["mail"] = ("ERROR", exc)

    return results


res = asyncio_run(live())
for name, payload in res.items():
    if isinstance(payload, tuple) and isinstance(payload[0], str):
        print(f"LIVE SKIP {name}: {payload[1]}")
        continue
    r, elapsed = payload
    print(f"LIVE {name} ({elapsed:.1f}s): {r}")
    if "error" in r:
        print(f"  -> upstream reported: {r['error']}")

print()
print("FAILED:", failures if failures else "none")
sys.exit(1 if failures else 0)
