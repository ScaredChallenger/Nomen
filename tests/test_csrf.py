"""CSRF middleware: reject cross-origin state-changing requests.

Run: .venv/bin/python tests/test_csrf.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from fingerprint.web.app import app  # noqa: E402

failures = []


def check(label, cond, detail=""):
    if cond:
        print(f"ok   {label}")
    else:
        print(f"FAIL {label} {detail}")
        failures.append(label)


client = TestClient(app)

burn_payload = {"identity": "alice", "target": "example.com"}

# POST with allowed origin → not blocked (no 403)
r = client.post(
    "/api/opsec/burn", json=burn_payload, headers={"origin": "http://127.0.0.1:8123"}
)
check("allowed origin not blocked (expect != 403)", r.status_code != 403, r.status_code)

# POST with allowed localhost origin → not blocked
r = client.post(
    "/api/opsec/burn", json=burn_payload, headers={"origin": "http://localhost:8123"}
)
check("localhost origin not blocked (expect != 403)", r.status_code != 403, r.status_code)

# POST with disallowed origin → 403
r = client.post(
    "/api/opsec/burn", json=burn_payload, headers={"origin": "http://evil.example.com"}
)
check("disallowed origin → 403", r.status_code == 403, r.status_code)

# POST with no origin → allowed (CLI / curl / programmatic clients)
r = client.post("/api/opsec/burn", json=burn_payload)
check("no origin → allowed (expect != 403)", r.status_code != 403, r.status_code)

# GET with disallowed origin → read-only, not checked (expect != 403)
r = client.get("/api/health", headers={"origin": "http://evil.example.com"})
check("GET disallowed origin → not 403", r.status_code != 403, r.status_code)

# DELETE with disallowed origin → 403
r = client.delete("/api/opsec/burn/1", headers={"origin": "http://evil.example.com"})
check("DELETE disallowed origin → 403", r.status_code == 403, r.status_code)

# PUT with disallowed origin → 403
r = client.put("/api/settings", json={}, headers={"origin": "http://evil.example.com"})
check("PUT disallowed origin → 403", r.status_code == 403, r.status_code)

print()
print("FAILED:", failures if failures else "none")
sys.exit(1 if failures else 0)
