"""Offline check: security headers are present on responses."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from fingerprint.web.app import app  # noqa: E402

failures: list[str] = []


def check(label: str, cond: bool, detail: str = "") -> None:
    if cond:
        print(f"ok   {label}")
    else:
        print(f"FAIL {label} {detail}")
        failures.append(label)


client = TestClient(app)
resp = client.get("/api/health")

check("health returns 200", resp.status_code == 200, str(resp.status_code))
check(
    "x-frame-options DENY",
    resp.headers.get("x-frame-options") == "DENY",
    resp.headers.get("x-frame-options"),
)
check(
    "x-content-type-options nosniff",
    resp.headers.get("x-content-type-options") == "nosniff",
    resp.headers.get("x-content-type-options"),
)
check(
    "referrer-policy no-referrer",
    resp.headers.get("referrer-policy") == "no-referrer",
    resp.headers.get("referrer-policy"),
)
csp = resp.headers.get("content-security-policy", "")
check(
    "content-security-policy present",
    "default-src 'self'" in csp,
    csp,
)

print()
if failures:
    print(f"FAILED: {len(failures)} check(s): {failures}")
    sys.exit(1)
print(f"ALL OK: {len(failures)} failures")
sys.exit(0)
