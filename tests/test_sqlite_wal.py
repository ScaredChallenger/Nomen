"""Offline check: all SQLite databases open in WAL journal mode."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

failures: list[str] = []


def check(label: str, cond: bool, detail: str = "") -> None:
    if cond:
        print(f"ok   {label}")
    else:
        print(f"FAIL {label} {detail}")
        failures.append(label)


def _journal_mode(conn) -> str:
    row = conn.execute("PRAGMA journal_mode").fetchone()
    return str(row[0]).lower() if row else ""


# watchlist.db
from fingerprint import watchlist  # noqa: E402

conn = watchlist._connect()
try:
    check(
        "watchlist db journal_mode=wal",
        _journal_mode(conn) == "wal",
        _journal_mode(conn),
    )
finally:
    conn.close()

# graph.db
from fingerprint import graph  # noqa: E402

conn = graph._conn()
try:
    check("graph db journal_mode=wal", _journal_mode(conn) == "wal", _journal_mode(conn))
finally:
    conn.close()

# opsec.db
from fingerprint.opsec import EgressManager  # noqa: E402

mgr = EgressManager(db_path=str(ROOT / "data" / "test_opsec_wal.db"))
conn = mgr._connect()
try:
    check("opsec db journal_mode=wal", _journal_mode(conn) == "wal", _journal_mode(conn))
finally:
    conn.close()
os.remove(str(ROOT / "data" / "test_opsec_wal.db"))

print()
if failures:
    print(f"FAILED: {len(failures)} check(s): {failures}")
    sys.exit(1)
print(f"ALL OK: {len(failures)} failures")
sys.exit(0)
