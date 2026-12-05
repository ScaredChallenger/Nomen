"""Assert-based checks for Lane C batch (fingerprint/batch.py).

Run: PYTHONPATH= py -3.12 tests/test_batch.py

The live check runs one ip job with two real addresses (8.8.8.8, 1.1.1.1)
against the live network and finishes in well under a minute.
"""

from __future__ import annotations

import asyncio
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import fingerprint.batch as batch  # noqa: E402

failures: list[str] = []


def check(label, cond, detail=""):
    if cond:
        print(f"ok   {label}")
    else:
        print(f"FAIL {label} {detail}")
        failures.append(label)


def fresh_db():
    tmp = Path(tempfile.mkdtemp()) / "batch.db"
    orig = batch.DB_PATH
    batch.DB_PATH = tmp
    return orig


def restore_db(orig):
    batch.DB_PATH = orig


# ---------------------------------------------------------------------------
# 1. _clean_items: blanks stripped, de-duplicated, order kept, cap 200
# ---------------------------------------------------------------------------
cleaned = batch._clean_items(["  ", "8.8.8.8", "", "1.1.1.1", "8.8.8.8", " 1.1.1.1 "])
check("clean items strips blanks and dupes", cleaned == ["8.8.8.8", "1.1.1.1"], cleaned)

many = [f"item-{i}" for i in range(250)]
check("clean items caps at 200", len(batch._clean_items(many)) == 200)


# ---------------------------------------------------------------------------
# 2. Live 2-item ip job end to end
# ---------------------------------------------------------------------------
orig_db = fresh_db()
batch._ensure_schema()
try:
    info = batch.submit(
        ["8.8.8.8", "1.1.1.1"], query_type="ip", concurrency=2, timeout=10.0, pacing_s=0
    )
    check("submit returns job_id and count", info == {"job_id": info["job_id"], "count": 2}, info)
    job_id = info["job_id"]

    deadline = time.time() + 55
    state = None
    while time.time() < deadline:
        st = batch.status(job_id)
        state = st["state"]
        if state in ("done", "cancelled"):
            break
        time.sleep(0.5)
    check("job reached terminal state", state == "done", state)

    st = batch.status(job_id)
    check("status total == 2", st["total"] == 2, st)
    check("status done == 2", st["done"] == 2, st)
    check("status hits == 2", st["hits"] == 2, st)
    check("two item rows", len(st["items"]) == 2, st)
    for item in st["items"]:
        check(f"item {item['query']} total == 1", item["total"] == 1, item)
        check(f"item {item['query']} hits == 1", item["hits"] == 1, item)
        check(f"item {item['query']} no error", item["error"] is None, item)

    res = batch.results(job_id)
    check("results len 2", len(res) == 2, res)
    for item in res:
        check("item results len 1", len(item["results"]) == 1, item)
        check("platform_id ip_lookup", item["results"][0]["platform_id"] == "ip_lookup", item)
        check("exists True", item["results"][0]["exists"] is True, item)

    # csv export
    csv_path = Path(tempfile.mkdtemp()) / "batch.csv"
    out = batch.export_csv(job_id, str(csv_path))
    check("export_csv returns path", out == str(csv_path), out)
    check("csv file exists", csv_path.exists(), str(csv_path))
    lines = csv_path.read_text(encoding="utf-8").splitlines()
    check("csv header", lines[0] == "job_id,query,query_type,item_hits,item_total,platform_id,platform_name,exists,error,latency_ms,profile_url,profile_json", lines[0])
    check("csv two data rows", len(lines) == 3, lines)

    # jobs list contains the job
    listed = batch.jobs(limit=5)
    check("jobs list contains job", any(j["job_id"] == job_id for j in listed), listed)

finally:
    restore_db(orig_db)


# ---------------------------------------------------------------------------
# 3. Bad item never raises; error recorded, job still done
# ---------------------------------------------------------------------------
orig_search = batch.Searcher.search

async def _raises_for_boom(self, query):
    if query == "boom-item":
        raise RuntimeError("boom")
    async for r in orig_search(self, query):
        yield r


orig_db = fresh_db()
batch._ensure_schema()
batch.Searcher.search = _raises_for_boom
try:
    info = batch.submit(["8.8.8.8", "boom-item"], query_type="ip", concurrency=2, timeout=8.0, pacing_s=0)
    check("bad item submit does not raise", info["count"] == 2, info)
    job_id = info["job_id"]
    deadline = time.time() + 30
    while time.time() < deadline:
        if batch.status(job_id)["state"] == "done":
            break
        time.sleep(0.5)
    st = batch.status(job_id)
    check("job done despite bad item", st["state"] == "done", st)
    bad = [i for i in st["items"] if i["query"] == "boom-item"][0]
    check("bad item recorded as done with error", bad["state"] == "done" and bad["error"], bad)
    good = [i for i in st["items"] if i["query"] == "8.8.8.8"][0]
    check("good item still hit", good["hits"] == 1 and good["error"] is None, good)
finally:
    batch.Searcher.search = orig_search
    restore_db(orig_db)


# ---------------------------------------------------------------------------
# 4. Cancel: remaining items cancelled, sweep stops
# ---------------------------------------------------------------------------
orig_db = fresh_db()
batch._ensure_schema()
orig_process = batch._process


async def _slow(item_id, query, sem, cancel, timeout, query_type):
    await asyncio.sleep(60)  # never finishes on its own


batch._process = _slow
try:

    async def _cancel_scenario():
        info = batch.submit(["8.8.8.8", "1.1.1.1"], query_type="ip", concurrency=1, timeout=8.0, pacing_s=0)
        job_id = info["job_id"]
        await asyncio.sleep(0.4)
        st = batch.status(job_id)
        started = [i for i in st["items"] if i["state"] in ("queued", "running")]
        check("sweep dispatched both items", len(started) == 2, st)

        check("cancel returns true", batch.cancel(job_id) is True, None)
        await asyncio.sleep(0.4)

        st = batch.status(job_id)
        check("state cancelled", st["state"] == "cancelled", st)
        check("done == total == 2", st["done"] == st["total"] == 2, st)
        check("all items cancelled", all(i["state"] == "cancelled" for i in st["items"]), st)
        check("second cancel returns false", batch.cancel(job_id) is False, None)

    asyncio.run(_cancel_scenario())
finally:
    batch._process = orig_process
    restore_db(orig_db)


# ---------------------------------------------------------------------------
# recover + retry validation (no network)
# ---------------------------------------------------------------------------
def _recover_retry_checks():
    import sqlite3 as _sq

    orig_db = batch.DB_PATH
    tmp = tempfile.mkdtemp()
    batch.DB_PATH = Path(tmp) / "batch.db"
    batch._ensure_schema()
    conn = batch._connect()
    conn.execute(
        "INSERT INTO jobs (job_id, query_type, state, total, done, hits, started_at, concurrency, timeout, pacing_s) "
        "VALUES ('stuck', 'ip', 'running', 1, 0, 0, '2026-12-01T00:00:00+00:00', 1, 10, 1)"
    )
    conn.commit(); conn.close()
    n = batch.recover()
    check("recover marks a stuck running job", n == 1 and batch.status("stuck")["state"] == "interrupted", batch.status("stuck"))
    try:
        batch.retry("does-not-exist")
        check("retry unknown raises", False, "no exception")
    except ValueError:
        check("retry unknown raises", True, None)
    batch.DB_PATH = orig_db
    shutil.rmtree(tmp, ignore_errors=True)

_recover_retry_checks()

# ---------------------------------------------------------------------------
# summary
# ---------------------------------------------------------------------------
if failures:
    print(f"\n{len(failures)} FAILURES: {failures}")
    sys.exit(1)
print("\nall batch checks passed")
