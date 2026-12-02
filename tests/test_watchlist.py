"""Assert-based smoke checks for Lane E watchlist (offline, deterministic).

Run: PYTHONPATH= py -3.12 tests/test_watchlist.py
"""
from __future__ import annotations

import asyncio
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import fingerprint.watchlist as wl  # noqa: E402
from fingerprint.models import ProfileFields, SearchResult  # noqa: E402

failures = []


def check(label, cond, detail=""):
    if cond:
        print(f"ok   {label}")
    else:
        print(f"FAIL {label} {detail}")
        failures.append(label)


# --- point DB at a throwaway file (mirrors tests/test_core.py hist.DB_PATH trick) ---
tmp = Path(tempfile.mkdtemp()) / "watchlist.db"
wl.DB_PATH = tmp

# --- fake sweep: deterministic, no network ---
async def fake_sweep(query: str, timeout: float, platforms=None):
    return [
        SearchResult(
            platform_id="github",
            platform_name="GitHub",
            exists=True,
            profile_url="https://github.com/alice",
            profile=ProfileFields(username="alice", display_name="Alice", followers_count=3),
        ),
        SearchResult(platform_id="gitlab", platform_name="GitLab", exists=False),
    ]


wl._sweep = fake_sweep
wl._ensure_schema()

# --- add / targets ---
t1 = wl.add("alice")
check("add returns id/query/type/added_at",
      t1["id"] == 1 and t1["query"] == "alice" and t1["query_type"] == "username"
      and isinstance(t1["added_at"], str) and t1.get("existing") is False,
      t1)
t1b = wl.add("alice")
check("re-adding the same target returns the existing row",
      t1b["id"] == t1["id"] and t1b.get("existing") is True, t1b)
t2 = wl.add("bob", "email")
check("add query_type email", t2["query_type"] == "email", t2)
tg = wl.targets()
check("targets lists both", len(tg) == 2 and tg[0]["query"] == "alice" and tg[1]["query"] == "bob", tg)
check("targets fields", set(tg[0]) == {"id", "query", "query_type", "added_at", "last_run"}, tg[0])

# --- first run ---
r1 = asyncio.run(wl.run_target(t1["id"]))
check("run_target first_run shape",
      set(r1) == {"target_id", "query", "run_at", "hits", "total", "changes", "first_run"}, r1)
check("run_target first_run True", r1["first_run"] is True, r1)
check("run_target hits/total", r1["hits"] == 1 and r1["total"] == 2, r1)
check("run_target added github", r1["changes"] == {"added": ["github"], "removed": [], "changed": []}, r1)

s1 = wl.snapshot(t1["id"])
check("snapshot returns payload+sha256+run_at",
      set(s1) == {"payload", "sha256", "run_at"} and s1["payload"]["github"]["exists"] is True, s1)
check("sha256 matches canonical payload",
      s1["sha256"] == wl._sha(s1["payload"]), s1)
check("snapshot canonical key-order independent",
      wl._sha({"b": 1, "a": 2}) == wl._sha({"a": 2, "b": 1}))

# --- second run: unchanged diff ---
r2 = asyncio.run(wl.run_target(t1["id"]))
check("run_target second run first_run False", r2["first_run"] is False, r2)
check("run_target unchanged diff", r2["changes"] == {"added": [], "removed": [], "changed": []}, r2)

# --- history ---
h = wl.history(t1["id"])
check("history has 2 runs", len(h) == 2, h)
check("history newest first", h[0]["run_at"] >= h[1]["run_at"], h)
check("history fields", set(h[0]) == {"run_at", "hits", "total", "changes", "first_run"}, h[0])
check("history first_run flags", h[0]["first_run"] is False and h[1]["first_run"] is True, h)

# --- mutate stored snapshot artificially -> change detection ---
alt_payload = {
    "github": {"exists": False},
    "gitlab": {"exists": True, "profile": {"username": "bob"}},
}
conn = wl._connect()
conn.execute("UPDATE snapshots SET payload = ?, sha256 = ? WHERE target_id = ?",
             (wl._canonical(alt_payload), wl._sha(alt_payload), t1["id"]))
conn.commit()
conn.close()
r3 = asyncio.run(wl.run_target(t1["id"]))
check("mutated snapshot flips: added github, removed gitlab",
      r3["changes"] == {"added": ["github"], "removed": ["gitlab"], "changed": []}, r3)

# --- changed detection on profile field drift ---
drift_payload = {
    "github": {"exists": True, "profile": {"username": "alice", "followers_count": 99}},
    "gitlab": {"exists": False},
}
conn = wl._connect()
conn.execute("UPDATE snapshots SET payload = ?, sha256 = ? WHERE target_id = ?",
             (wl._canonical(drift_payload), wl._sha(drift_payload), t1["id"]))
conn.commit()
conn.close()
r4 = asyncio.run(wl.run_target(t1["id"]))
check("profile drift -> changed github", r4["changes"] == {"added": [], "removed": [], "changed": ["github"]}, r4)

# --- run_all ---
ra = asyncio.run(wl.run_all())
check("run_all shape", set(ra) == {"runs", "changed"}, ra)
check("run_all runs count", len(ra["runs"]) == 2, ra)

# --- remove ---
check("remove bob", wl.remove(t2["id"]) is True)
check("targets after remove", [t["query"] for t in wl.targets()] == ["alice"], wl.targets())
check("remove twice is False", wl.remove(t2["id"]) is False)
check("remove unknown id", wl.remove(99999) is False)
check("cascade: snapshot removed with target", wl.snapshot(t2["id"]) is None)

# --- error paths ---
check("run_target unknown id", "error" in asyncio.run(wl.run_target(99999)))
check("snapshot unknown id", wl.snapshot(99999) is None)

print()
print("FAILED:", failures if failures else "none")
sys.exit(1 if failures else 0)
