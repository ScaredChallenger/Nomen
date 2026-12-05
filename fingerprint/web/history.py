"""Search history stored in SQLite for the web dashboard."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

# Anchored to the repo root: the old CWD-relative name silently created a second
# database (with its own empty history) whenever the server was started from
# anywhere but the project directory.
from fingerprint.constants import ROOT_DIR

DB_PATH = str(ROOT_DIR / "fingerprint_history.db")

# Query types the UI can filter on; anything else is legacy junk.
KNOWN_QUERY_TYPES = {"username", "email", "phone", "name", "people", "address", "map", "domain", "data", "ip", "ipaddress"}


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS searches ("
        "  id INTEGER PRIMARY KEY AUTOINCREMENT,"
        "  query TEXT NOT NULL,"
        "  query_type TEXT NOT NULL,"
        "  started_at TEXT NOT NULL,"
        "  completed_at TEXT NOT NULL,"
        "  duration_ms REAL NOT NULL,"
        "  hits INTEGER NOT NULL,"
        "  total INTEGER NOT NULL"
        ")"
    )
    conn.commit()
    return conn


def log_search(
    query: str,
    query_type: str,
    started_at: str,
    completed_at: str,
    duration_ms: float,
    hits: int,
    total: int,
) -> int:
    conn = get_db()
    try:
        cur = conn.execute(
            "INSERT INTO searches (query, query_type, started_at, completed_at, duration_ms, hits, total)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (query, query_type, started_at, completed_at, duration_ms, hits, total),
        )
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def get_recent(limit: int = 50) -> list[dict[str, Any]]:
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT * FROM searches ORDER BY started_at DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def clear_history() -> int:
    conn = get_db()
    try:
        cur = conn.execute("DELETE FROM searches")
        conn.commit()
        return cur.rowcount
    finally:
        conn.close()


def list_searches(
    query_type: str | None = None,
    q: str | None = None,
    limit: int = 200,
) -> list[dict[str, Any]]:
    """History rows, newest first, with optional type and substring filters."""
    sql = "SELECT * FROM searches"
    where: list[str] = []
    args: list[Any] = []
    if query_type and query_type != "all":
        where.append("query_type = ?")
        args.append(query_type)
    else:
        # legacy rows written before the type validation existed (e.g. "bogus")
        where.append("query_type IN (%s)" % ",".join("?" * len(KNOWN_QUERY_TYPES)))
        args.extend(sorted(KNOWN_QUERY_TYPES))
    if q:
        where.append("query LIKE ?")
        args.append(f"%{q}%")
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY started_at DESC LIMIT ?"
    args.append(max(1, min(500, limit)))
    conn = get_db()
    try:
        return [dict(r) for r in conn.execute(sql, args).fetchall()]
    finally:
        conn.close()


def delete_search(search_id: int) -> int:
    conn = get_db()
    try:
        cur = conn.execute("DELETE FROM searches WHERE id = ?", (search_id,))
        conn.commit()
        return cur.rowcount
    finally:
        conn.close()


def history_counts() -> dict[str, int]:
    """Row counts per query type, for the history filter chips."""
    conn = get_db()
    try:
        rows = conn.execute("SELECT query_type, COUNT(*) AS n FROM searches GROUP BY query_type").fetchall()
        return {r["query_type"]: r["n"] for r in rows}
    finally:
        conn.close()
