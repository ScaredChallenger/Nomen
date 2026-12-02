"""MCP stdio server for the Nomen capability layer (Lane G).

Transports newline-delimited JSON-RPC 2.0 on stdin/stdout. Stdout carries
protocol messages only; diagnostics go to stderr.

Methods: initialize, tools/list, tools/call, ping, notifications/initialized (ignored, no reply).
Tools:
  nomen_resolve(query, type="username")        identity sweep over registered platforms
  nomen_graph_neighbours(node, depth=1)        lazy fingerprint.graph import
  nomen_watchlist_add(query, type="username")  persistent watch target (SQLite)
  nomen_watchlist_run()                        re-run every watch target, diff snapshots

Result shape conventions:
  resolve   {query, query_type, started_at, completed_at, duration_ms, hits,
             misses, total, results} or {error}
  neighbours{...graph result...} or {"error": "graph module unavailable"} when
             the integrator has not landed fingerprint.graph yet
  watch add {id, query, query_type, added_at}
  watch run {runs: [{target_id, query, run_at, hits, total, changes, first_run}], changed}

Accuracy limits: resolve results are platform candidates, not confirmed
identities; network outages and rate limits surface as {error} objects, never
raised exceptions. Neighbours degrades gracefully until fingerprint.graph exists.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import sqlite3
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
DB_PATH = DATA_DIR / "watchlist.db"

PROTOCOL_VERSION = "2024-11-05"
SERVER_NAME = "nomen"
SERVER_VERSION = "0.1.0"

TOOLS: tuple[dict[str, Any], ...] = (
    {
        "name": "nomen_resolve",
        "description": "Resolve an identity query across registered platforms.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Username, email, phone, domain, or name to resolve.",
                },
                "type": {
                    "type": "string",
                    "enum": ["username", "email", "phone", "name", "address", "domain", "ip"],
                    "default": "username",
                    "description": "Query type, matches the sidebar panes.",
                },
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "nomen_graph_neighbours",
        "description": "Graph neighbours of a node (fingerprint.graph, integrator-owned).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "node": {"type": "string", "description": "Node identifier."},
                "depth": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 5,
                    "default": 1,
                    "description": "Neighbourhood depth.",
                },
            },
            "required": ["node"],
            "additionalProperties": False,
        },
    },
    {
        "name": "nomen_watchlist_add",
        "description": "Add a query to the persistent watchlist.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Query to watch.",
                },
                "type": {
                    "type": "string",
                    "enum": ["username", "email", "phone", "name", "address", "domain", "ip"],
                    "default": "username",
                    "description": "Query type.",
                },
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "nomen_watchlist_run",
        "description": "Run every watch target and diff against its last snapshot.",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
)

QUERY_TYPES = ("username", "email", "phone", "name", "address", "domain", "ip")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _log(message: str) -> None:
    print(f"[nomen mcp] {message}", file=sys.stderr)


# ------------------------------------------------------------------ JSON-RPC


def _json_rpc(
    result: Any = None,
    error: dict[str, Any] | None = None,
    id: Any = None,
) -> dict[str, Any]:
    response: dict[str, Any] = {"jsonrpc": "2.0", "id": id}
    if error is None:
        response["result"] = result or {}
    else:
        response["error"] = error
    return response


def _rpc_error(code: int, message: str, data: Any = None) -> dict[str, Any]:
    error: dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        error["data"] = data
    return error


class _ToolError(Exception):
    def __init__(self, code: int, message: str, data: Any = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data


def _handle(request: Any) -> dict[str, Any] | None:
    """Dispatch one parsed JSON-RPC request. None = notification, no reply."""
    try:
        if not isinstance(request, dict):
            return _json_rpc(error=_rpc_error(-32700, "Parse error"), id=None)
        method = request.get("method")
        rid = request.get("id")
        if not isinstance(method, str):
            return _json_rpc(error=_rpc_error(-32600, "Invalid Request"), id=rid)

        if method == "notifications/initialized":
            return None  # notifications are never answered
        if method == "initialize":
            return _json_rpc(result=_initialize(request.get("params") or {}), id=rid)
        if method == "tools/list":
            return _json_rpc(result={"tools": list(TOOLS)}, id=rid)
        if method == "ping":
            return _json_rpc(result={}, id=rid)
        if method == "tools/call":
            tool_result = _tool_call(request.get("params") or {})
            return _json_rpc(
                result={"content": [{"type": "text", "text": json.dumps(tool_result, ensure_ascii=False)}]},
                id=rid,
            )
        return _json_rpc(
            error=_rpc_error(-32601, "Method not found", data=method), id=rid
        )
    except _ToolError as e:
        return _json_rpc(error=_rpc_error(e.code, e.message, data=e.data), id=request.get("id") if isinstance(request, dict) else None)
    except Exception as e:  # never let the server die on a bad message
        _log(f"unhandled error handling {request!r}: {e}\n{traceback.format_exc()}")
        rid = request.get("id") if isinstance(request, dict) else None
        return _json_rpc(error=_rpc_error(-32603, "Internal error"), id=rid)


def _initialize(params: Any) -> dict[str, Any]:
    if not isinstance(params, dict):
        params = {}
    return {
        "protocolVersion": PROTOCOL_VERSION,
        "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
        "capabilities": {"tools": {}},
    }


# ------------------------------------------------------------------ tools


def _tool_call(params: Any) -> dict[str, Any]:
    if not isinstance(params, dict):
        raise _ToolError(-32602, "Invalid params", data="params must be an object")
    name = params.get("name")
    arguments = params.get("arguments") or {}
    if not isinstance(arguments, dict):
        raise _ToolError(-32602, "Invalid params", data="arguments must be an object")
    if name == "nomen_resolve":
        return _resolve(arguments.get("query"), arguments.get("type", "username"))
    if name == "nomen_graph_neighbours":
        return _graph_neighbours(arguments.get("node"), arguments.get("depth", 1))
    if name == "nomen_watchlist_add":
        return _watchlist_add(arguments.get("query"), arguments.get("type", "username"))
    if name == "nomen_watchlist_run":
        return _watchlist_run()
    raise _ToolError(-32602, "Method not found", data=f"Unknown tool: {name!r}")


async def _resolve_async(query: str, qtype: str) -> dict[str, Any]:
    from fingerprint.searcher import Searcher

    results: list[dict[str, Any]] = []
    started_at = completed_at = duration_ms = None
    async with Searcher(concurrency=8, timeout=8.0, query_type=qtype) as searcher:
        async for result in searcher.search(query):
            results.append(result.to_dict())
        job = searcher._job
        if job is not None:
            started_at = job.started_at
            completed_at = job.completed_at
            duration_ms = job.duration_ms
    hits = [r for r in results if r.get("exists")]
    return {
        "query": query,
        "query_type": qtype,
        "started_at": job.started_at,
        "completed_at": job.completed_at,
        "duration_ms": job.duration_ms,
        "hits": hits,
        "misses": [r for r in results if not r.get("exists")],
        "total": len(results),
        "results": results,
    }


def _resolve(query: Any, qtype: Any) -> dict[str, Any]:
    if not isinstance(query, str) or not query.strip():
        return {"error": "query must be a non-empty string"}
    qtype = qtype if qtype in QUERY_TYPES else "username"
    try:
        return asyncio.run(_resolve_once(query.strip(), qtype))
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}


async def _resolve_once(query: str, qtype: str) -> dict[str, Any]:
    """Run the sweep, then close the shared Chromium.

    Tier 2 platforms launch Playwright; leaving it open makes CPython print
    "Event loop is closed" on stderr once asyncio.run returns.
    """
    try:
        return await _resolve_async(query, qtype)
    finally:
        try:
            from fingerprint.checkers.tier2 import shutdown_browser
            await shutdown_browser()
        except Exception:
            pass


def _graph_neighbours(node: Any, depth: Any) -> dict[str, Any]:
    if not isinstance(node, str) or not node.strip():
        return {"error": "node must be a non-empty string"}
    try:
        depth = int(depth)
    except (TypeError, ValueError):
        depth = 1
    depth = max(1, min(depth, 5))
    try:
        from fingerprint import graph  # lazy; integrator lands this module
    except ImportError:
        return {"error": "graph module unavailable"}
    if not hasattr(graph, "neighbours"):
        return {"error": "graph module has no neighbours function"}
    try:
        return graph.neighbours(node.strip(), depth)
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}


# ------------------------------------------------------------------ watchlist


def _db_connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """CREATE TABLE IF NOT EXISTS targets (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        query TEXT NOT NULL,
        query_type TEXT NOT NULL DEFAULT 'username',
        added_at TEXT NOT NULL
    )"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS snapshots (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        target_id INTEGER NOT NULL,
        run_at TEXT NOT NULL,
        hits INTEGER NOT NULL,
        total INTEGER NOT NULL,
        payload_sha TEXT NOT NULL,
        payload TEXT NOT NULL,
        first_run INTEGER NOT NULL,
        changes TEXT NOT NULL
    )"""
    )
    conn.commit()
    return conn


def _watchlist_add(query: Any, qtype: Any) -> dict[str, Any]:
    if not isinstance(query, str) or not query.strip():
        return {"error": "query must be a non-empty string"}
    query = query.strip()
    qtype = qtype if qtype in QUERY_TYPES else "username"
    added_at = _now()
    conn = _db_connect()
    try:
        cur = conn.execute(
            "INSERT INTO targets (query, query_type, added_at) VALUES (?, ?, ?)",
            (query, qtype, added_at),
        )
        conn.commit()
        return {"id": cur.lastrowid, "query": query, "query_type": qtype, "added_at": added_at}
    finally:
        conn.close()


def _payload(results: list[dict[str, Any]]) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    for result in results:
        pid = result.get("platform_id")
        profile = result.get("profile") or {}
        payload[str(pid)] = {
            "exists": bool(result.get("exists")),
            "profile": {k: profile[k] for k in sorted(profile)},
        }
    return payload


def _changes(old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    return {
        "added": sorted(set(new) - set(old)),
        "removed": sorted(set(old) - set(new)),
        "changed": sorted(pid for pid in set(old) & set(new) if old[pid] != new[pid]),
    }


def _run_target(target_id: int, query: str, qtype: str) -> dict[str, Any]:
    run_at = _now()
    result = _resolve(query, qtype)
    results = result.get("results", []) if isinstance(result, dict) and "error" not in result else []
    payload = _payload(results)
    payload_text = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    payload_sha = hashlib.sha256(payload_text.encode("utf-8")).hexdigest()
    hits = sum(1 for r in results if r.get("exists"))
    conn = _db_connect()
    try:
        row = conn.execute(
            "SELECT payload FROM snapshots WHERE target_id = ? ORDER BY id DESC LIMIT 1",
            (target_id,),
        ).fetchone()
        if row is None:
            first_run = True
            changes = {"added": [], "removed": [], "changed": []}
        else:
            first_run = False
            changes = _changes(json.loads(row[0]), payload)
        conn.execute(
            "INSERT INTO snapshots "
            "(target_id, run_at, hits, total, payload_sha, payload, first_run, changes) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (target_id, run_at, hits, len(results), payload_sha, payload_text, int(first_run), json.dumps(changes, sort_keys=True)),
        )
        conn.commit()
    finally:
        conn.close()
    return {
        "target_id": target_id,
        "query": query,
        "run_at": run_at,
        "hits": hits,
        "total": len(results),
        "changes": changes,
        "first_run": first_run,
    }


def _watchlist_run() -> dict[str, Any]:
    conn = _db_connect()
    try:
        targets = conn.execute(
            "SELECT id, query, query_type FROM targets ORDER BY id"
        ).fetchall()
    finally:
        conn.close()
    runs: list[dict[str, Any]] = []
    changed = 0
    for target_id, query, qtype in targets:
        run = _run_target(int(target_id), str(query), str(qtype))
        runs.append(run)
        if run["changes"]["added"] or run["changes"]["removed"] or run["changes"]["changed"]:
            changed += 1
    return {"runs": runs, "changed": changed}


# ------------------------------------------------------------------ stdio loop


def main() -> None:
    _log(f"{SERVER_NAME} stdio mcp server running (protocol {PROTOCOL_VERSION})")
    while True:
        line = sys.stdin.readline()
        if not line:
            return  # EOF
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except json.JSONDecodeError:
            response = _json_rpc(error=_rpc_error(-32700, "Parse error"), id=None)
        else:
            response = _handle(request)
        if response is None:
            continue
        sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
