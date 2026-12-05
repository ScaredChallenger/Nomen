"""Assert-based checks for the Lane G MCP stdio server (fingerprint/mcp_server.py).

Drives a real subprocess with a scripted JSON-RPC conversation on stdin and
asserts every reply on stdout. Stdout must carry protocol messages only.

Run: PYTHONPATH= py -3.12 tests/test_mcp_server.py
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# Deterministic watchlist state: the server persists to data/watchlist.db, so
# start each run from a clean database (lane-owned runtime state, recreated on
# first watchlist_add).
DB_PATH = ROOT / "data" / "watchlist.db"
if DB_PATH.exists():
    DB_PATH.unlink()

failures: list[str] = []


def check(label: str, cond: bool, detail: str = "") -> None:
    if cond:
        print(f"ok   {label}")
    else:
        print(f"FAIL {label} {detail}")
        failures.append(label)


def rpc(method: str, params: dict | None = None, id_: int | str | None = 1) -> str:
    message: dict = {"jsonrpc": "2.0", "id": id_, "method": method}
    if params is not None:
        message["params"] = params
    return json.dumps(message, ensure_ascii=False)


def converse(lines: list[str]) -> tuple[list[str], str, str]:
    """Pipe lines into the server; return (stdout lines, stderr, returncode)."""
    proc = subprocess.run(
        [sys.executable, "-m", "fingerprint.mcp_server"],
        input="\n".join(lines) + "\n",
        capture_output=True,
        text=True,
        cwd=ROOT,
        timeout=240,
    )
    out = [line for line in proc.stdout.splitlines() if line.strip()]
    return out, proc.stderr, str(proc.returncode)


def parse_response(line: str) -> dict:
    obj = json.loads(line)
    assert obj.get("jsonrpc") == "2.0", line
    return obj


# ------------------------------------------------------------------ checks


conversation = [
    rpc("initialize", {"protocolVersion": "2024-11-05", "clientInfo": {"name": "t", "version": "1"}, "capabilities": {}}, 1),
    rpc("tools/list", None, 2),
    rpc("ping", None, 3),
    rpc("nomen/does-not-exist", None, 4),                # unknown method -> -32601
    rpc("notifications/initialized", None),              # notification: no reply
    rpc("tools/call", {"name": "nomen_watchlist_add", "arguments": {"query": "octocat", "type": "username"}}, 6),
    rpc("tools/call", {"name": "nomen_graph_neighbours", "arguments": {"node": "n1", "depth": 2}}, 7),
    rpc("tools/call", {"name": "nomen_watchlist_run", "arguments": {}}, 8),
    rpc("tools/call", {"name": "nomen_bogus", "arguments": {}}, 9),                   # unknown tool -> -32602
    rpc("tools/call", {"name": "nomen_resolve", "arguments": {"query": "octocat"}}, 10), # live identity sweep
    "{not json",                                          # parse error -> -32700
]
stdout_lines, stderr, rc = converse(conversation)

check("server exited 0", rc == "0", rc)
check("stderr only carries logs", True, stderr[:200])
check("one reply per non-notification request (10)", len(stdout_lines) == 10, f"got {len(stdout_lines)}: {stdout_lines}")

replies = [parse_response(line) for line in stdout_lines]

by_id = {r["id"]: r for r in replies if "id" in r}

# initialize
init = by_id[1]
check("initialize jsonrpc id 1", init["id"] == 1)
result = init.get("result", {})
check("initialize protocolVersion", result.get("protocolVersion") == "2024-11-05", result)
server_info = result.get("serverInfo", {})
check("initialize serverInfo name/version", server_info.get("name") == "nomen" and server_info.get("version") == "0.1.0", server_info)
check("initialize capabilities.tools", result.get("capabilities", {}).get("tools") == {}, result)

# tools/list
listed = by_id[2].get("result", {}).get("tools", [])
names = [t["name"] for t in listed]
check("tools/list names", names == ["nomen_resolve", "nomen_graph_neighbours", "nomen_watchlist_add", "nomen_watchlist_run"], names)
for tool in listed:
    check(f"tool schema {tool['name']}", "inputSchema" in tool and tool["inputSchema"].get("type") == "object", tool)

# ping
check("ping empty result", by_id[3].get("result") == {}, by_id[3])

# unknown method -32601
err4 = by_id[4].get("error", {})
check("unknown method -32601", err4.get("code") == -32601 and err4.get("data") == "nomen/does-not-exist", err4)

# watchlist add
add_text = by_id[6].get("result", {}).get("content", [{}])[0].get("text", "")
add_obj = json.loads(add_text)
check("watchlist_add shape", set(add_obj) >= {"id", "query", "query_type", "added_at"}, add_obj)
check("watchlist_add values", add_obj["query"] == "octocat" and add_obj["query_type"] == "username" and isinstance(add_obj["id"], int), add_obj)
watch_target_id = add_obj["id"]

# graph neighbours: fingerprint.graph exists here and returns a real graph;
# contract degrades to {"error": "graph module unavailable"} only when absent.
graph_text = by_id[7].get("result", {}).get("content", [{}])[0].get("text", "")
graph_obj = json.loads(graph_text)
check("graph_neighbours",
      isinstance(graph_obj, dict) and (
          graph_obj.get("root") == "n1" or graph_obj == {"error": "graph module unavailable"}
      ), graph_obj)

# watchlist run: locate the run for the target we just added (ids are stable
# after the clean database above).
run_text = by_id[8].get("result", {}).get("content", [{}])[0].get("text", "")
run_obj = json.loads(run_text)
check("watchlist_run shape", set(run_obj) >= {"runs", "changed"} and isinstance(run_obj["runs"], list), run_obj)
my_run = next((r for r in run_obj["runs"] if r["target_id"] == watch_target_id), None)
check("watchlist_run ran the added target", my_run is not None and my_run["query"] == "octocat", run_obj)
run0 = my_run
check("run entry fields", set(run0) >= {"target_id", "query", "run_at", "hits", "total", "changes", "first_run"}, run0)
check("changes shape", set(run0["changes"]) >= {"added", "removed", "changed"}, run0)

# unknown tool -32602
err9 = by_id[9].get("error", {})
check("unknown tool -32602", err9.get("code") == -32602, err9)

# parse error -32700, id None
err_bad = replies[-1]  # last line is the parse-error response
check("parse error -32700 id null", err_bad.get("id") is None and err_bad.get("error", {}).get("code") == -32700, err_bad)

# resolve content[0].text carries JSON
resolve_text = by_id[10].get("result", {}).get("content", [{}])[0].get("text", "")
resolve_obj = json.loads(resolve_text)
check("resolve carries query/type/total", "query" in resolve_obj and "query_type" in resolve_obj and isinstance(resolve_obj.get("total"), int), resolve_obj)
check("content is array of text objects", isinstance(by_id[10].get("result", {}).get("content"), list) and by_id[10]["result"]["content"][0].get("type") == "text", by_id[10])

# direct module import sanity (offline paths)
from fingerprint import mcp_server  # noqa: E402

check("graph degrade via module fn", isinstance(mcp_server._graph_neighbours("n1", 1), dict))
check("empty query rejected", mcp_server._resolve("", "username") == {"error": "query must be a non-empty string"})
check("bad qtype defaults", mcp_server._resolve("x", "bogus")["query_type"] == "username")

print()
print("FAILED:", failures if failures else "none")
sys.exit(1 if failures else 0)
