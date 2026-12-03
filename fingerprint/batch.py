"""Batch lane — run one search query across many items, persisted in SQLite.

Public API:
    submit(items, query_type="username", concurrency=3, timeout=DEFAULT_TIMEOUT, pacing_s=2.0)
        -> {"job_id", "count"}
    status(job_id) -> {"job_id","query_type","state","total","done","hits",
                       "started_at","finished_at","items":[...]} or None
    results(job_id) -> [{"query","hits","total","results":[...]}]
    cancel(job_id) -> bool
    export_csv(job_id, path) -> str
    jobs(limit=20) -> [ {...} ]

Storage: data/batch.db (tables jobs, items). One asyncio.Task per job runs the
sweep inside the current event loop (falls back to a blocking asyncio.run when
no loop is running). Concurrency is bounded by a semaphore; items are paced by
pacing_s between dispatch starts. Per-item failures are recorded in items.error
and never raised. Cancelling marks every not-yet-finished item cancelled and
stops the sweep.

Search is read-only via fingerprint.searcher.Searcher (checkers only).
Timestamps: ISO 8601 UTC, seconds precision.

Accuracy limits: hit/miss comes straight from each checker; a checker that
errored counts as a miss for that item. Keyless sources only, so results reflect
what keyless endpoints return — rate-limited or blocked endpoints yield errors,
not hits.
"""

from __future__ import annotations

import asyncio
import csv
import json
import sqlite3
import time as _time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fingerprint.searcher import Searcher
from fingerprint.constants import DEFAULT_TIMEOUT

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "batch.db"

MAX_ITEMS = 200

ALLOWED_TYPES = {
    "username", "email", "phone", "name", "people",
    "address", "map", "domain", "data", "ip", "ip_lookup", "ipaddress",
}
_TERMINAL = ("done", "cancelled", "interrupted")
_RUNNING_STATES = ("queued", "running")

_RUNNERS: dict[str, asyncio.Task] = {}
_CANCELS: dict[str, asyncio.Event] = {}
_RUNNING: dict[str, set[asyncio.Task]] = {}

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    job_id TEXT PRIMARY KEY,
    query_type TEXT NOT NULL,
    state TEXT NOT NULL,
    total INTEGER NOT NULL DEFAULT 0,
    done INTEGER NOT NULL DEFAULT 0,
    hits INTEGER NOT NULL DEFAULT 0,
    started_at TEXT,
    finished_at TEXT,
    concurrency INTEGER NOT NULL,
    timeout REAL NOT NULL,
    pacing_s REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT NOT NULL REFERENCES jobs(job_id) ON DELETE CASCADE,
    query TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'queued',
    hits INTEGER NOT NULL DEFAULT 0,
    total INTEGER NOT NULL DEFAULT 0,
    error TEXT,
    payload TEXT,
    started_at TEXT,
    finished_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_items_job_id ON items(job_id);
"""


def _ts() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _ensure_schema() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    try:
        conn.executescript(SCHEMA)
        conn.commit()
    finally:
        conn.close()


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _clean_items(items: list[str]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for it in items:
        q = (it or "").strip()
        if not q or q in seen:
            continue
        seen.add(q)
        out.append(q)
    return out[:MAX_ITEMS]


def submit(
    items: list[str],
    query_type: str = "username",
    concurrency: int = 3,
    timeout: float = DEFAULT_TIMEOUT,
    pacing_s: float = 2.0,
) -> dict[str, Any]:
    """Create a batch job and start its sweep. Raises ValueError on a bad type."""
    if query_type not in ALLOWED_TYPES:
        raise ValueError(
            f"unknown query_type {query_type!r}; use one of {sorted(ALLOWED_TYPES)}"
        )
    cleaned = _clean_items(items)
    # Clamp operator-controlled pacing so a form can't disable rate limiting.
    pacing_s = min(60.0, max(0.0, float(pacing_s)))
    job_id = uuid.uuid4().hex
    now = _ts()
    _ensure_schema()
    conn = _connect()
    try:
        conn.execute(
            "INSERT INTO jobs "
            "(job_id, query_type, state, total, done, hits, started_at, finished_at, concurrency, timeout, pacing_s) "
            "VALUES (?, ?, 'queued', ?, 0, 0, ?, NULL, ?, ?, ?)",
            (job_id, query_type, len(cleaned), now, concurrency, timeout, pacing_s),
        )
        for q in cleaned:
            conn.execute(
                "INSERT INTO items (job_id, query, state) VALUES (?, ?, 'queued')",
                (job_id, q),
            )
        conn.commit()
    finally:
        conn.close()

    _start_runner(job_id, concurrency, timeout, pacing_s, query_type)
    return {"job_id": job_id, "count": len(cleaned)}


def _start_runner(
    job_id: str, concurrency: int, timeout: float, pacing_s: float, query_type: str
) -> None:
    async def _go() -> None:
        await _run_job(job_id, concurrency, timeout, pacing_s, query_type)

    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        asyncio.run(_go())
        return
    task = loop.create_task(_go())
    _RUNNERS[job_id] = task
    task.add_done_callback(lambda _t: _RUNNERS.pop(job_id, None))


async def _pace(delay: float, cancel: asyncio.Event) -> None:
    if delay <= 0:
        return
    deadline = _time.monotonic() + delay
    while True:
        remaining = deadline - _time.monotonic()
        if remaining <= 0 or cancel.is_set():
            return
        await asyncio.sleep(min(0.05, remaining))


async def _run_job(
    job_id: str, concurrency: int, timeout: float, pacing_s: float, query_type: str
) -> None:
    cancel = _CANCELS.get(job_id)
    if cancel is None:
        cancel = asyncio.Event()
        _CANCELS[job_id] = cancel
    _set_job_state(job_id, "running", started_at=_ts())
    items = _fetch_queued_items(job_id)
    sem = asyncio.Semaphore(max(1, int(concurrency)))
    running: set[asyncio.Task] = set()
    _RUNNING[job_id] = running
    try:
        for item_id, query in items:
            if cancel.is_set():
                break
            task = asyncio.create_task(
                _process(item_id, query, sem, cancel, timeout, query_type)
            )
            running.add(task)
            task.add_done_callback(running.discard)
            await _pace(pacing_s, cancel)
        if running:
            await asyncio.gather(*running, return_exceptions=True)
    finally:
        _RUNNING.pop(job_id, None)
        _CANCELS.pop(job_id, None)
    if cancel.is_set():
        _mark_remaining_cancelled(job_id)
        _finalize_job(job_id, "cancelled")
    else:
        _finalize_job(job_id, "done")


async def _process(
    item_id: int,
    query: str,
    sem: asyncio.Semaphore,
    cancel: asyncio.Event,
    timeout: float,
    query_type: str,
) -> None:
    try:
        # OPSEC cooldown — skip burned targets instead of searching them
        try:
            from fingerprint.opsec import EgressManager

            if EgressManager().is_burned("operator", query):
                _set_item_done(item_id, 0, 0, [])
                return
        except Exception:
            # OPSEC check failure must not block the sweep
            pass
        async with sem:
            if cancel.is_set():
                _set_item_state(item_id, "cancelled")
                return
            _set_item_state(item_id, "running")
            results: list[dict[str, Any]] = []
            async with Searcher(timeout=timeout, query_type=query_type) as searcher:
                async for result in searcher.search(query):
                    results.append(result.to_dict())
            hits = sum(1 for r in results if r.get("exists"))
            _set_item_done(item_id, hits, len(results), results)
    except asyncio.CancelledError:
        _set_item_state(item_id, "cancelled")
        raise
    except Exception as exc:  # per-item errors are recorded, never raised
        _set_item_error(item_id, f"{type(exc).__name__}: {exc}")


def status(job_id: str) -> dict[str, Any] | None:
    _ensure_schema()
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT job_id, query_type, state, total, done, hits, started_at, finished_at "
            "FROM jobs WHERE job_id = ?",
            (job_id,),
        ).fetchone()
        if row is None:
            return None
        rows = conn.execute(
            "SELECT query, state, hits, total, error FROM items WHERE job_id = ? ORDER BY id",
            (job_id,),
        ).fetchall()
    finally:
        conn.close()
    return {
        "job_id": row["job_id"],
        "query_type": row["query_type"],
        "state": row["state"],
        "total": row["total"],
        "done": row["done"],
        "hits": row["hits"],
        "started_at": row["started_at"],
        "finished_at": row["finished_at"],
        "items": [
            {
                "query": r["query"],
                "state": r["state"],
                "hits": r["hits"],
                "total": r["total"],
                "error": r["error"],
            }
            for r in rows
        ],
    }


def results(job_id: str) -> list[dict[str, Any]]:
    _ensure_schema()
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT query, hits, total, payload FROM items WHERE job_id = ? ORDER BY id",
            (job_id,),
        ).fetchall()
    finally:
        conn.close()
    out: list[dict[str, Any]] = []
    for r in rows:
        out.append(
            {
                "query": r["query"],
                "hits": r["hits"],
                "total": r["total"],
                "results": json.loads(r["payload"] or "[]"),
            }
        )
    return out


def cancel(job_id: str) -> bool:
    _ensure_schema()
    conn = _connect()
    try:
        row = conn.execute("SELECT state FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
    finally:
        conn.close()
    if row is None or row["state"] in _TERMINAL:
        return False

    ev = _CANCELS.get(job_id)
    if ev is None:
        ev = asyncio.Event()
        _CANCELS[job_id] = ev
    ev.set()

    now = _ts()
    conn = _connect()
    try:
        conn.execute(
            "UPDATE items SET state = 'cancelled', finished_at = ? "
            "WHERE job_id = ? AND state IN ('queued', 'running')",
            (now, job_id),
        )
        conn.execute(
            "UPDATE jobs SET state = 'cancelled', finished_at = ? WHERE job_id = ?",
            (now, job_id),
        )
        conn.commit()
    finally:
        conn.close()
    for task in list(_RUNNING.get(job_id, ())):
        task.cancel()
    return True


def recover() -> int:
    """Mark jobs left running/queued by a dead process as interrupted.

    Called once at import: a server restart drops the in-memory sweeps, and
    without this the rows would sit in 'running' forever with no task to drive
    them. Interrupted jobs keep their finished items and can be retried.
    """
    _ensure_schema()
    now = _ts()
    conn = _connect()
    try:
        cur = conn.execute(
            "UPDATE jobs SET state = 'interrupted', finished_at = ? "
            "WHERE state IN ('running', 'queued')",
            (now,),
        )
        conn.execute(
            "UPDATE items SET state = 'cancelled', finished_at = ? "
            "WHERE state IN ('running', 'queued')",
            (now,),
        )
        conn.commit()
        return int(cur.rowcount)
    finally:
        conn.close()


def retry(job_id: str) -> dict[str, Any]:
    """Requeue failed/cancelled items of a finished job and re-run them.

    Items that already completed keep their results; only the ones with an
    error (or left cancelled) are swept again. Raises ValueError for an unknown
    or still-running job.
    """
    _ensure_schema()
    st = status(job_id)
    if st is None:
        raise ValueError(f"unknown job_id: {job_id}")
    if st["state"] in ("running", "queued"):
        return {"job_id": job_id, "requeued": 0, "state": st["state"]}

    conn = _connect()
    try:
        job = conn.execute(
            "SELECT query_type, concurrency, timeout, pacing_s FROM jobs WHERE job_id = ?",
            (job_id,),
        ).fetchone()
        if job is None:
            raise ValueError(f"unknown job_id: {job_id}")
        cur = conn.execute(
            "UPDATE items SET state = 'queued', error = NULL, hits = 0, total = 0, "
            "payload = NULL, started_at = NULL, finished_at = NULL "
            "WHERE job_id = ? AND (error IS NOT NULL OR state = 'cancelled')",
            (job_id,),
        )
        requeued = int(cur.rowcount)
        done = conn.execute(
            "SELECT COUNT(*) AS c, COALESCE(SUM(hits), 0) AS h FROM items "
            "WHERE job_id = ? AND state = 'done'",
            (job_id,),
        ).fetchone()
        conn.execute(
            "UPDATE jobs SET state = 'queued', done = ?, hits = ?, finished_at = NULL "
            "WHERE job_id = ?",
            (done["c"], done["h"], job_id),
        )
        conn.commit()
    finally:
        conn.close()

    _start_runner(job_id, job["concurrency"], job["timeout"], job["pacing_s"], job["query_type"])
    return {"job_id": job_id, "requeued": requeued, "state": "running"}


def export_csv(job_id: str, path: str) -> str:
    st = status(job_id)
    if st is None:
        raise ValueError(f"unknown job_id: {job_id}")
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT i.query, i.hits, i.total, i.payload FROM items i "
            "WHERE i.job_id = ? ORDER BY i.id",
            (job_id,),
        ).fetchall()
    finally:
        conn.close()

    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(
            [
                "job_id",
                "query",
                "query_type",
                "item_hits",
                "item_total",
                "platform_id",
                "platform_name",
                "exists",
                "error",
                "latency_ms",
                "profile_url",
                "profile_json",
            ]
        )
        for r in rows:
            payload = json.loads(r["payload"] or "[]")
            if not payload:
                writer.writerow(
                    [job_id, r["query"], st["query_type"], r["hits"], r["total"]] + [""] * 7
                )
                continue
            for res in payload:
                profile = res.get("profile") or {}
                writer.writerow(
                    [
                        job_id,
                        r["query"],
                        st["query_type"],
                        r["hits"],
                        r["total"],
                        res.get("platform_id", ""),
                        res.get("platform_name", ""),
                        res.get("exists", ""),
                        res.get("error", ""),
                        res.get("latency_ms", ""),
                        profile.get("profile_url", "") if isinstance(profile, dict) else "",
                        json.dumps(profile, ensure_ascii=False),
                    ]
                )
    return str(path)


def jobs(limit: int = 20) -> list[dict[str, Any]]:
    _ensure_schema()
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT job_id, query_type, state, total, done, hits, started_at, finished_at "
            "FROM jobs ORDER BY started_at DESC, job_id DESC LIMIT ?",
            (int(limit),),
        ).fetchall()
    finally:
        conn.close()
    return [
        {
            "job_id": r["job_id"],
            "query_type": r["query_type"],
            "state": r["state"],
            "total": r["total"],
            "done": r["done"],
            "hits": r["hits"],
            "started_at": r["started_at"],
            "finished_at": r["finished_at"],
        }
        for r in rows
    ]


def _set_job_state(
    job_id: str, state: str, started_at: str | None = None, finished_at: str | None = None
) -> None:
    conn = _connect()
    try:
        conn.execute(
            "UPDATE jobs SET state = ?, started_at = COALESCE(?, started_at), finished_at = ? "
            "WHERE job_id = ?",
            (state, started_at, finished_at, job_id),
        )
        conn.commit()
    finally:
        conn.close()


def _finalize_job(job_id: str, state: str) -> None:
    now = _ts()
    conn = _connect()
    try:
        agg = conn.execute(
            "SELECT COUNT(*) FILTER (WHERE state NOT IN ('queued', 'running')) AS done, "
            "COALESCE(SUM(hits), 0) AS hits FROM items WHERE job_id = ?",
            (job_id,),
        ).fetchone()
        conn.execute(
            "UPDATE jobs SET state = ?, done = ?, hits = ?, finished_at = ? WHERE job_id = ?",
            (state, agg["done"], agg["hits"], now, job_id),
        )
        conn.commit()
    finally:
        conn.close()


def _fetch_queued_items(job_id: str) -> list[tuple[int, str]]:
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT id, query FROM items WHERE job_id = ? ORDER BY id", (job_id,)
        ).fetchall()
    finally:
        conn.close()
    return [(r["id"], r["query"]) for r in rows]


def _set_item_state(item_id: int, state: str) -> None:
    now = _ts()
    conn = _connect()
    try:
        conn.execute(
            "UPDATE items SET state = ?, started_at = ? WHERE id = ?",
            (state, now, item_id),
        )
        conn.commit()
    finally:
        conn.close()


def _set_item_done(
    item_id: int, hits: int, total: int, payload: list[dict[str, Any]]
) -> None:
    now = _ts()
    conn = _connect()
    try:
        conn.execute(
            "UPDATE items SET state = 'done', hits = ?, total = ?, payload = ?, finished_at = ? WHERE id = ?",
            (hits, total, json.dumps(payload, ensure_ascii=False), now, item_id),
        )
        conn.commit()
    finally:
        conn.close()


def _set_item_error(item_id: int, error: str) -> None:
    now = _ts()
    conn = _connect()
    try:
        conn.execute(
            "UPDATE items SET state = 'done', error = ?, finished_at = ? WHERE id = ?",
            (error, now, item_id),
        )
        conn.commit()
    finally:
        conn.close()


def _mark_remaining_cancelled(job_id: str) -> None:
    now = _ts()
    conn = _connect()
    try:
        conn.execute(
            "UPDATE items SET state = 'cancelled', finished_at = ? "
            "WHERE job_id = ? AND state IN ('queued', 'running')",
            (now, job_id),
        )
        conn.commit()
    finally:
        conn.close()


# A process that died mid-sweep must not leave jobs stuck as running forever.
try:
    recover()
except Exception:
    pass
