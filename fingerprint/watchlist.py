"""Watchlist — recurring identity sweeps with deterministic snapshot diffs.

Public API (Lane E contract signatures):
    add(query, query_type="username") -> dict
        Insert a watch target. -> {"id","query","query_type","added_at"}
    remove(target_id) -> bool
        Delete a target (cascades snapshot + run history). True if a row existed.
    targets() -> list[dict]
        id, query, query_type, added_at, last_run per target, ordered by id.
    snapshot(target_id) -> dict | None
        {"payload","sha256","run_at"} or None when the target was never run.
    run_target(target_id, timeout=15.0) -> dict   (async)
        {"target_id","query","run_at","hits","total","changes","first_run"}.
        changes = {"added":[pid,...],"removed":[pid,...],"changed":[pid,...]}.
    run_all(timeout=15.0) -> dict   (async)
        {"runs":[...],"changed":int}.
    history(target_id, limit=20) -> list[dict]
        Past runs, newest first.

Storage: SQLite at data/watchlist.db (tables targets, snapshots, runs).
Snapshot payload: canonical JSON
    {platform_id: {"exists": bool, "profile": {sorted profile fields}}}
with its sha256 stored alongside. Diffs compare old vs new payload deterministically
(sorted id lists). Network goes through fingerprint.searcher.Searcher, which reads
fingerprint.registry checker classes read-only — this module writes nothing there.

Accuracy limits: a platform is recorded missing (exists=False) both when it is truly
absent and when the upstream checker errored or was rate-limited, so a flip can look
like a change. Profile fields are best-effort extracts (regex on HTML for some
checkers) and may drift with upstream markup.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from fingerprint.models import SearchResult
from fingerprint.searcher import Searcher

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "watchlist.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS targets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    query TEXT NOT NULL,
    query_type TEXT NOT NULL DEFAULT 'username',
    added_at TEXT NOT NULL,
    last_run TEXT
);
CREATE TABLE IF NOT EXISTS snapshots (
    target_id INTEGER PRIMARY KEY REFERENCES targets(id) ON DELETE CASCADE,
    payload TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    created_at TEXT NOT NULL,
    run_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    target_id INTEGER NOT NULL REFERENCES targets(id) ON DELETE CASCADE,
    run_at TEXT NOT NULL,
    hits INTEGER NOT NULL,
    total INTEGER NOT NULL,
    changes TEXT NOT NULL,
    first_run INTEGER NOT NULL
);
"""


def _ts() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.row_factory = sqlite3.Row
    return conn



def _migrate_snapshots(conn: sqlite3.Connection) -> None:
    """Rebuild a legacy snapshots table into the current one-row-per-target shape.

    The first watchlist schema stored the *run* fields (hits, total, changes,
    first_run) inside snapshots with NOT NULL and no default, and keyed the table
    on an autoincrement ``id`` while the payload digest was ``payload_sha``. The
    current code writes only (target_id, payload, sha256, created_at, run_at),
    so an untouched legacy table fails every INSERT with
    ``NOT NULL constraint failed: snapshots.hits``. Rebuilding loses nothing that
    matters: the diff only needs the latest payload per target, and the run
    history lives in the ``runs`` table.
    """
    try:
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(snapshots)")}
    except sqlite3.Error:
        return
    if "payload_sha" not in cols:
        return  # already the current shape
    conn.execute("ALTER TABLE snapshots RENAME TO snapshots_legacy")
    conn.execute(
        """
        CREATE TABLE snapshots (
            target_id INTEGER PRIMARY KEY REFERENCES targets(id) ON DELETE CASCADE,
            payload TEXT NOT NULL,
            sha256 TEXT NOT NULL,
            created_at TEXT NOT NULL,
            run_at TEXT NOT NULL
        )
        """
    )
    # latest snapshot per target survives; the rest is re-derivable from runs.
    # keep only rows whose target still exists: the legacy table had no FK, so
    # deleting a target left orphan snapshots behind
    conn.execute(
        """
        INSERT INTO snapshots (target_id, payload, sha256, created_at, run_at)
        SELECT a.target_id, a.payload, a.payload_sha, a.run_at, a.run_at
        FROM snapshots_legacy AS a
        JOIN targets AS t ON t.id = a.target_id
        WHERE a.run_at = (SELECT MAX(b.run_at) FROM snapshots_legacy AS b
                          WHERE b.target_id = a.target_id)
        """
    )
    conn.execute("DROP TABLE snapshots_legacy")
    conn.commit()


def _ensure_schema() -> None:
    """Create the tables, then bring an older database up to the current columns.

    ``CREATE TABLE IF NOT EXISTS`` does nothing to a table that already exists, so a
    watchlist written by an earlier build kept its old column set and every query
    died with "no such column: last_run". Additive migration only, never drops data.
    """
    conn = _connect()
    try:
        conn.executescript(SCHEMA)
        _migrate_snapshots(conn)
        wanted = {
            "targets": {
                "query": "TEXT DEFAULT ''",
                "query_type": "TEXT DEFAULT 'username'",
                "added_at": "TEXT",
                "last_run": "TEXT",
            },
            # column names must match the SELECT/INSERT statements in this module,
            # otherwise an older database raises "no such column" at run time
            "snapshots": {
                "target_id": "INTEGER",
                "payload": "TEXT",
                "sha256": "TEXT",
                "created_at": "TEXT",
                "run_at": "TEXT",
            },
            "runs": {
                "target_id": "INTEGER",
                "run_at": "TEXT",
                "hits": "INTEGER DEFAULT 0",
                "total": "INTEGER DEFAULT 0",
                "changes": "TEXT",
                "first_run": "INTEGER DEFAULT 0",
            },
        }
        for table, cols in wanted.items():
            try:
                have = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
            except sqlite3.Error:
                continue
            for col, decl in cols.items():
                if col not in have:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")
        conn.commit()
    finally:
        conn.close()


def _canonical(payload: dict) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _sha(payload: dict) -> str:
    return hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()


def _payload_from_results(results: list[SearchResult]) -> dict:
    """{platform_id: {"exists": bool, "profile": {sorted fields}}} — stable by build."""
    payload: dict = {}
    for r in results:
        entry: dict = {"exists": bool(r.exists)}
        if r.profile is not None:
            entry["profile"] = dict(sorted(r.profile.to_dict().items()))
        payload[r.platform_id] = entry
    return payload


def _diff(old: dict, new: dict) -> dict:
    added: list[str] = []
    removed: list[str] = []
    changed: list[str] = []
    for pid in set(old) | set(new):
        o = old.get(pid)
        n = new.get(pid)
        if o is None:
            if n is not None and n.get("exists"):
                added.append(pid)
        elif n is None:
            if o.get("exists"):
                removed.append(pid)
        else:
            oe, ne = o.get("exists"), n.get("exists")
            if oe and not ne:
                removed.append(pid)
            elif ne and not oe:
                added.append(pid)
            elif oe and ne and o != n:
                changed.append(pid)
    return {"added": sorted(added), "removed": sorted(removed), "changed": sorted(changed)}


async def _sweep(query: str, timeout: float, platforms: list[str] | None = None) -> list[SearchResult]:
    """Run Searcher read-only; collect results in completion order."""
    out: list[SearchResult] = []
    async with Searcher(timeout=timeout, platforms=platforms) as searcher:
        async for result in searcher.search(query):
            out.append(result)
    return out



async def _close_browser() -> None:
    """Tier 2 checkers launch Chromium; close it so the web process does not
    accumulate a browser per run and one-shot callers do not see 'Event loop is
    closed' at exit."""
    try:
        from fingerprint.checkers.tier2 import shutdown_browser

        await shutdown_browser()
    except Exception:
        pass


def add(query: str, query_type: str = "username") -> dict:
    """Add a target. Adding the same query/type twice returns the existing row
    instead of stacking duplicates (the UI button fires once; retries happen)."""
    _ensure_schema()
    now = _ts()
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT id, added_at FROM targets WHERE query = ? AND query_type = ?",
            (query, query_type),
        ).fetchone()
        if row:
            return {"id": int(row["id"]), "query": query, "query_type": query_type,
                    "added_at": row["added_at"], "existing": True}
        cur = conn.execute(
            "INSERT INTO targets (query, query_type, added_at) VALUES (?, ?, ?)",
            (query, query_type, now),
        )
        conn.commit()
        target_id = int(cur.lastrowid)
    finally:
        conn.close()
    return {"id": target_id, "query": query, "query_type": query_type, "added_at": now, "existing": False}


def remove(target_id: int) -> bool:
    _ensure_schema()
    conn = _connect()
    try:
        cur = conn.execute("DELETE FROM targets WHERE id = ?", (target_id,))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def targets() -> list[dict]:
    _ensure_schema()
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT id, query, query_type, added_at, last_run FROM targets ORDER BY id"
        ).fetchall()
    finally:
        conn.close()
    return [
        {"id": r[0], "query": r[1], "query_type": r[2], "added_at": r[3], "last_run": r[4]}
        for r in rows
    ]


def snapshot(target_id: int) -> dict | None:
    _ensure_schema()
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT payload, sha256, run_at FROM snapshots WHERE target_id = ?",
            (target_id,),
        ).fetchone()
    finally:
        conn.close()
    if row is None:
        return None
    return {"payload": json.loads(row[0]), "sha256": row[1], "run_at": row[2]}


async def run_target(target_id: int, timeout: float = 15.0) -> dict:
    try:
        return await _run_target(target_id, timeout)
    finally:
        await _close_browser()


async def _run_target(target_id: int, timeout: float = 15.0) -> dict:
    _ensure_schema()
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT id, query, query_type FROM targets WHERE id = ?", (target_id,)
        ).fetchone()
        if row is None:
            return {"error": f"target {target_id} not found"}
        query = row[1]

        old_row = conn.execute(
            "SELECT payload FROM snapshots WHERE target_id = ?", (target_id,)
        ).fetchone()
        old_payload = json.loads(old_row[0]) if old_row is not None else None

        results = await _sweep(query, timeout)
        new_payload = _payload_from_results(results)
        new_json = _canonical(new_payload)
        new_sha = _sha(new_payload)
        run_at = _ts()

        first_run = old_payload is None
        if first_run:
            changes = {
                "added": sorted(
                    pid for pid, entry in new_payload.items() if entry.get("exists")
                ),
                "removed": [],
                "changed": [],
            }
        else:
            changes = _diff(old_payload, new_payload)

        hits = sum(1 for r in results if r.exists)
        total = len(results)

        if old_row is None:
            conn.execute(
                "INSERT INTO snapshots (target_id, payload, sha256, created_at, run_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (target_id, new_json, new_sha, run_at, run_at),
            )
        else:
            conn.execute(
                "UPDATE snapshots SET payload = ?, sha256 = ?, created_at = ?, run_at = ? "
                "WHERE target_id = ?",
                (new_json, new_sha, run_at, run_at, target_id),
            )
        conn.execute(
            "UPDATE targets SET last_run = ? WHERE id = ?", (run_at, target_id)
        )
        conn.execute(
            "INSERT INTO runs (target_id, run_at, hits, total, changes, first_run) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (target_id, run_at, hits, total, json.dumps(changes, sort_keys=True), int(first_run)),
        )
        conn.commit()
    finally:
        conn.close()
    return {
        "target_id": target_id,
        "query": query,
        "run_at": run_at,
        "hits": hits,
        "total": total,
        "changes": changes,
        "first_run": first_run,
    }


async def run_all(timeout: float = 15.0) -> dict:
    try:
        return await _run_all(timeout)
    finally:
        await _close_browser()


async def _run_all(timeout: float = 15.0) -> dict:
    _ensure_schema()
    all_targets = targets()
    runs: list[dict] = []
    changed = 0
    for t in all_targets:
        res = await run_target(int(t["id"]), timeout=timeout)
        runs.append(res)
        if res.get("first_run") or any(res.get("changes", {}).values()):
            changed += 1
    return {"runs": runs, "changed": changed}


def history(target_id: int, limit: int = 20) -> list[dict]:
    _ensure_schema()
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT run_at, hits, total, changes, first_run FROM runs "
            "WHERE target_id = ? ORDER BY run_at DESC, id DESC LIMIT ?",
            (target_id, int(limit)),
        ).fetchall()
    finally:
        conn.close()
    return [
        {
            "run_at": r[0],
            "hits": r[1],
            "total": r[2],
            "changes": json.loads(r[3]),
            "first_run": bool(r[4]),
        }
        for r in rows
    ]
