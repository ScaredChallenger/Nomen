"""Assert-based smoke checks for the parts that had real bugs (no test framework).

Run: py -3.12 tests/test_core.py
"""
import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fingerprint.checkers.people import handle_candidates          # noqa: E402
from fingerprint.web import history as hist                        # noqa: E402
from fingerprint.web.settings import DEFAULTS, _coerce             # noqa: E402

failures = []


def check(label, cond, detail=""):
    if cond:
        print(f"ok   {label}")
    else:
        print(f"FAIL {label} {detail}")
        failures.append(label)


# --- people: candidate shapes must be composite only (bare first/last match strangers)
c = handle_candidates("Ada Lovelace")
check("candidates contain firstlast", "adalovelace" in c, c)
check("no bare first name", "ada" not in c, c)
check("no bare last name", "lovelace" not in c, c)
check("single-token name yields nothing", handle_candidates("Prince") == [], handle_candidates("Prince"))
check("accents stripped", "josegarcia" in handle_candidates("José García"))

# --- settings: a hostile form cannot poison the config
clamped = _coerce({"timeout": 1, "concurrency": 999, "history_enabled": "yes"})
check("timeout floor", clamped["timeout"] == 3.0, clamped)
check("concurrency ceiling", clamped["concurrency"] == 50, clamped)
check("history_enabled coerced to bool", clamped["history_enabled"] is True, clamped)
check("junk timeout ignored", "timeout" not in _coerce({"timeout": "abc"}), _coerce({"timeout": "abc"}))
check("defaults intact",
      set(DEFAULTS) == {"history_enabled", "graph_enabled", "timeout", "concurrency", "api_keys"},
      sorted(DEFAULTS))

# --- history: legacy rows with unknown types must never reach the UI
tmp = Path(tempfile.mkdtemp()) / "hist.db"
orig = hist.DB_PATH
hist.DB_PATH = str(tmp)
try:
    conn = hist.get_db()
    for q, t in (("octocat", "username"), ("octocat", "bogus"), ("x", "email")):
        conn.execute(
            "INSERT INTO searches (query, query_type, started_at, completed_at, duration_ms, hits, total)"
            " VALUES (?,?,?,?,?,?,?)", (q, t, "2026-01-01T00:00:00", "2026-01-01T00:00:01", 1.0, 1, 1))
    conn.commit()
    conn.close()
    rows = hist.list_searches()
    check("legacy bogus row hidden", all(r["query_type"] != "bogus" for r in rows), rows)
    check("known rows kept", len(rows) == 2, rows)
    check("delete by id works", hist.delete_search(rows[0]["id"]) == 1)
    check("clear wipes all", hist.clear_history() >= 1)
finally:
    hist.DB_PATH = orig

# --- ip checker: normalisation and the refusals that need no network
import asyncio                                                  # noqa: E402
from fingerprint.checkers.ip import IPChecker                   # noqa: E402

async def _ip_cases():
    chk = IPChecker(timeout=5)
    private = await chk.check("192.168.1.1")
    loop = await chk.check("127.0.0.1")
    bad = await chk.check("not-a-host-zzq9.invalid")
    empty = await chk.check("   ")
    return private, loop, bad, empty

priv, lp, bad, empty = asyncio.run(_ip_cases())
check("private IP refused", priv.exists is False and "private" in (priv.error or "").lower(), priv.error)
check("loopback refused", lp.exists is False, lp.error)
check("unresolvable host refused", bad.exists is False and "neither" in (bad.error or ""), bad.error)
check("empty input refused", empty.exists is False, empty.error)

# --- graph: ingest creates nodes/edges, misses create nothing, ids are canonical
import tempfile as _tf, os as _os                                         # noqa: E402
from fingerprint import graph as _graph                                   # noqa: E402

_gdb = _os.path.join(_tf.mkdtemp(), "g.db")
_hit = {"platform_id": "github", "platform_name": "GitHub", "exists": True,
        "profile_url": "https://github.com/octocat",
        "profile": {"username": "octocat", "extra": {"email": "octo@example.com"}}}
_res = _graph.ingest_result("octo@example.com", "email", _hit, db_path=_gdb)
_nodes = {n["id"] for n in _graph.neighbours(_graph.node_id("email", "octo@example.com"), db_path=_gdb)["nodes"]}
check("graph ingest adds edges", _res["edges"] >= 2, _res)
check("graph links email to platform", "platform:github" in _nodes, sorted(_nodes))
check("graph links email to handle", "username:octocat" in _nodes, sorted(_nodes))
_miss = _graph.ingest_result("nobody@example.org", "email",
                             {"platform_id": "x", "exists": False}, db_path=_gdb)
check("graph ignores misses", _miss["edges"] == 0, _miss)
check("graph ids are canonical", _graph.node_id("Email", "  OCTO@Example.com ") == "email:octo@example.com")

# --- watchlist: adding the same target twice must not stack duplicates
import fingerprint.watchlist as _wl                                        # noqa: E402
from pathlib import Path as _P                                             # noqa: E402
_wdb = _P(_tf.mkdtemp()) / "w.db"
_orig_wdb = _wl.DB_PATH
_wl.DB_PATH = _wdb
try:
    _a = _wl.add("octocat", "username")
    _b = _wl.add("octocat", "username")
    check("watchlist ipso facto dedupes", _a["id"] == _b["id"] and _b.get("existing") is True, (_a, _b))
    check("watchlist lists one row", len(_wl.targets()) == 1, _wl.targets())
finally:
    _wl.DB_PATH = _orig_wdb

# --- query-type allow-list matches the sidebar/panes
from fingerprint.web.app import ALLOWED_QUERY_TYPES       # noqa: E402
check("allow-list covers every pane type",
      {"username", "email", "phone", "name", "address", "domain", "ip"} <= ALLOWED_QUERY_TYPES,
      ALLOWED_QUERY_TYPES)

print()
print("FAILED:", failures if failures else "none")
sys.exit(1 if failures else 0)
