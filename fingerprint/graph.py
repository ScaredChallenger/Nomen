"""Entity graph — every result becomes a node and an edge.

The point of this module is that a lookup stops being a dead end. An email that
hits Gravatar yields a name; the name yields handles; a handle yields a profile
whose bio links yield another handle. Stored as a graph, those are edges, and the
next pivot is a query away instead of a memory exercise.

Storage: ``data/graph.db`` (SQLite).

Nodes are keyed ``<kind>:<normalised value>`` with a fixed set of kinds:
``username, email, phone, name, domain, ip, url, platform, asn``.

Edges carry a relation and the source that justified them, because an edge with
no provenance is a rumour:

* ``account_on``      identity -> platform (a hit)
* ``resolves_to``     domain/hostname -> ip
* ``located_in``      ip -> place label (city, country)
* ``owns_netblock``   asn -> domain/ip
* ``same_person``     identity -> identity (only when a source asserts it, e.g. a
  profile field, never guessed)
* ``mentions``        profile -> email/handle found in a field
"""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from fingerprint.constants import DATA_DIR

DB_PATH = str(DATA_DIR / "graph.db")

KINDS = {"username", "email", "phone", "name", "domain", "ip", "url", "platform", "asn"}

# Field keys that are themselves identifiers, mapped to the node kind they create.
_IDENTITY_KEYS = {
    "email": "email",
    "recovery_email": "email",
    "secondary_email": "email",
    "username": "username",
    "handle": "username",
    "handles": "username",
    "handle_candidates": "username",
    "candidates": "username",
    "phone": "phone",
    "security_phone": "phone",
    "domain": "domain",
    "resolved_from": "domain",
    "ip": "ip",
    "latitude": None,
}

_SCHEMA = """
CREATE TABLE IF NOT EXISTS nodes (
    id          TEXT PRIMARY KEY,
    kind        TEXT NOT NULL,
    value       TEXT NOT NULL,
    label       TEXT,
    attrs       TEXT,
    first_seen  TEXT NOT NULL,
    last_seen   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_nodes_kind ON nodes(kind);
CREATE TABLE IF NOT EXISTS edges (
    src         TEXT NOT NULL,
    dst         TEXT NOT NULL,
    relation    TEXT NOT NULL,
    source      TEXT,
    weight      REAL DEFAULT 1.0,
    first_seen  TEXT NOT NULL,
    last_seen   TEXT NOT NULL,
    PRIMARY KEY (src, dst, relation)
);
CREATE INDEX IF NOT EXISTS idx_edges_dst ON edges(dst);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _norm(value: str) -> str:
    return re.sub(r"\s+", " ", str(value).strip().lower())


def node_id(kind: str, value: str) -> str:
    """Canonical id for an entity, e.g. ``email:ada@example.com``.

    Kind is case-insensitive so callers cannot accidentally mint a second
    namespace with "Email" next to "email".
    """
    kind = str(kind).strip().lower()
    if kind not in KINDS:
        raise ValueError(f"unknown node kind {kind!r}; expected one of {sorted(KINDS)}")
    return f"{kind}:{_norm(value)}"


def _conn(db_path: str | None = None) -> sqlite3.Connection:
    path = db_path or DB_PATH
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(_SCHEMA)
    return conn


def upsert_node(
    kind: str,
    value: str,
    label: str | None = None,
    attrs: dict[str, Any] | None = None,
    db_path: str | None = None,
) -> str:
    """Insert or refresh a node and return its id."""
    nid = node_id(kind, value)
    now = _now()
    conn = _conn(db_path)
    try:
        row = conn.execute("SELECT attrs FROM nodes WHERE id = ?", (nid,)).fetchone()
        merged = {}
        if row and row["attrs"]:
            try:
                merged = json.loads(row["attrs"])
            except Exception:
                merged = {}
        if attrs:
            merged.update({k: v for k, v in attrs.items() if v is not None})
        conn.execute(
            "INSERT INTO nodes (id, kind, value, label, attrs, first_seen, last_seen)"
            " VALUES (?,?,?,?,?,?,?)"
            " ON CONFLICT(id) DO UPDATE SET"
            "   label = COALESCE(excluded.label, nodes.label),"
            "   attrs = excluded.attrs,"
            "   last_seen = excluded.last_seen",
            (nid, kind, str(value), label or None, json.dumps(merged) if merged else None, now, now),
        )
        conn.commit()
        return nid
    finally:
        conn.close()


def add_edge(
    src_kind: str,
    src_value: str,
    dst_kind: str,
    dst_value: str,
    relation: str,
    source: str | None = None,
    weight: float = 1.0,
    db_path: str | None = None,
) -> tuple[str, str]:
    """Create an edge and both endpoints. Re-seeing an edge bumps weight and last_seen."""
    src = upsert_node(src_kind, src_value, db_path=db_path)
    dst = upsert_node(dst_kind, dst_value, db_path=db_path)
    now = _now()
    conn = _conn(db_path)
    try:
        conn.execute(
            "INSERT INTO edges (src, dst, relation, source, weight, first_seen, last_seen)"
            " VALUES (?,?,?,?,?,?,?)"
            " ON CONFLICT(src, dst, relation) DO UPDATE SET"
            "   weight = edges.weight + 1,"
            "   source = COALESCE(excluded.source, edges.source),"
            "   last_seen = excluded.last_seen",
            (src, dst, relation, source, weight, now, now),
        )
        conn.commit()
        return src, dst
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Ingestion
# ---------------------------------------------------------------------------

def _iter_identity_values(key: str, value: Any) -> Iterable[tuple[str, str]]:
    kind = _IDENTITY_KEYS.get(key)
    if kind is None:
        return []
    if isinstance(value, str) and value.strip():
        return [(kind, value.strip())]
    if isinstance(value, (list, tuple)):
        out = []
        for item in value:
            if isinstance(item, str) and item.strip():
                out.append((kind, item.strip()))
            elif isinstance(item, dict):
                for k in ("handle", "name", "email", "ip"):
                    if isinstance(item.get(k), str) and item[k].strip():
                        out.append((_IDENTITY_KEYS.get(k) or "username", item[k].strip()))
        return out
    return []


def ingest_result(
    query: str,
    query_type: str,
    result: dict[str, Any],
    db_path: str | None = None,
) -> dict[str, int]:
    """Record one streamed SearchResult. Returns counts of nodes and edges added.

    ``result`` is the dict shape the SSE stream emits (platform_id, platform_name,
    exists, profile{...}). Only hits create identity edges; misses are ignored,
    because absence is not a relationship.
    """
    kind = {
        "username": "username",
        "email": "email",
        "phone": "phone",
        "name": "name",
        "people": "name",
        "domain": "domain",
        "data": "domain",
        "ip": "ip",
        "address": "name",
    }.get(query_type, "username")

    nodes = 0
    edges = 0
    qid = upsert_node(kind, query, db_path=db_path)
    nodes += 1

    if not result.get("exists"):
        return {"nodes": nodes, "edges": 0}

    platform_id = result.get("platform_id") or "unknown"
    platform_name = result.get("platform_name") or platform_id
    upsert_node("platform", platform_id, label=platform_name, db_path=db_path)
    add_edge(
        kind, query, "platform", platform_id, "account_on",
        source=result.get("profile_url") or None, db_path=db_path,
    )
    edges += 1

    profile = result.get("profile") or {}
    extra = profile.get("extra") or {}

    # Identity-bearing profile fields become nodes of their own.
    for key, value in list(profile.items()) + list(extra.items()):
        for sub_kind, sub_value in _iter_identity_values(key, value):
            if sub_kind == kind and _norm(sub_value) == _norm(query):
                continue
            upsert_node(sub_kind, sub_value, db_path=db_path)
            relation = "same_person" if sub_kind in {"email", "phone", "username", "name"} else "mentions"
            add_edge(
                kind, query, sub_kind, sub_value, relation,
                source=f"{platform_id}:{key}", db_path=db_path,
            )
            edges += 1

    # Platform-specific structure worth keeping as edges.
    if platform_id == "domain_data":
        for ip in extra.get("ips") or []:
            add_edge("domain", query, "ip", ip, "resolves_to", source="dns", db_path=db_path)
            edges += 1
        whois = extra.get("whois") or {}
        if whois.get("registrar"):
            upsert_node("platform", f"registrar:{_norm(whois['registrar'])}", label=whois["registrar"], db_path=db_path)
            add_edge("domain", query, "platform", f"registrar:{_norm(whois['registrar'])}", "registered_by",
                     source="whois", db_path=db_path)
            edges += 1
    elif platform_id == "ip_lookup":
        if extra.get("asn"):
            add_edge("ip", query, "asn", extra["asn"], "announced_by", source="ipwho.is", db_path=db_path)
            edges += 1
        if extra.get("org"):
            upsert_node("platform", f"org:{_norm(extra['org'])}", label=extra["org"], db_path=db_path)
            add_edge("ip", query, "platform", f"org:{_norm(extra['org'])}", "owned_by",
                     source="ipwho.is", db_path=db_path)
            edges += 1
        place = ", ".join(p for p in (extra.get("city"), extra.get("country")) if p)
        if place:
            upsert_node("platform", f"place:{_norm(place)}", label=place, db_path=db_path)
            add_edge("ip", query, "platform", f"place:{_norm(place)}", "located_near",
                     source="ipwho.is", db_path=db_path)
            edges += 1
    elif platform_id == "people":
        for match in extra.get("matches") or []:
            handle = match.get("handle")
            if not handle:
                continue
            add_edge("name", query, "username", handle, "same_person" if match.get("exact") else "similar_handle",
                     source=match.get("platform"), db_path=db_path)
            edges += 1
    qid = qid  # keeps the id available for callers that log it
    return {"nodes": nodes, "edges": edges}


# ---------------------------------------------------------------------------
# Queries
# ---------------------------------------------------------------------------

def node(nid: str, db_path: str | None = None) -> dict[str, Any] | None:
    conn = _conn(db_path)
    try:
        row = conn.execute("SELECT * FROM nodes WHERE id = ?", (nid,)).fetchone()
        return _row_to_node(row) if row else None
    finally:
        conn.close()


def _row_to_node(row: sqlite3.Row) -> dict[str, Any]:
    attrs = {}
    if row["attrs"]:
        try:
            attrs = json.loads(row["attrs"])
        except Exception:
            attrs = {}
    return {
        "id": row["id"],
        "kind": row["kind"],
        "value": row["value"],
        "label": row["label"],
        "attrs": attrs,
        "first_seen": row["first_seen"],
        "last_seen": row["last_seen"],
    }


def neighbours(nid: str, depth: int = 1, limit: int = 100, db_path: str | None = None) -> dict[str, Any]:
    """Breadth-first neighbourhood around a node, both directions."""
    if depth < 1:
        depth = 1
    depth = min(depth, 3)
    limit = max(1, min(limit, 500))
    conn = _conn(db_path)
    try:
        seen = {nid}
        frontier = [nid]
        out_edges: list[dict[str, Any]] = []
        for _ in range(depth):
            next_frontier: list[str] = []
            for current in frontier:
                rows = conn.execute(
                    "SELECT * FROM edges WHERE src = ? OR dst = ? ORDER BY weight DESC LIMIT ?",
                    (current, current, limit),
                ).fetchall()
                for r in rows:
                    out_edges.append({
                        "src": r["src"], "dst": r["dst"], "relation": r["relation"],
                        "source": r["source"], "weight": r["weight"],
                    })
                    other = r["dst"] if r["src"] == current else r["src"]
                    if other not in seen:
                        seen.add(other)
                        next_frontier.append(other)
                    if len(seen) >= limit:
                        break
                if len(seen) >= limit:
                    break
            frontier = next_frontier
            if not frontier or len(seen) >= limit:
                break

        nodes_rows = conn.execute(
            "SELECT * FROM nodes WHERE id IN (%s)" % ",".join("?" * len(seen)), list(seen)
        ).fetchall()
        return {
            "root": nid,
            "nodes": [_row_to_node(r) for r in nodes_rows],
            "edges": out_edges,
            "truncated": len(seen) >= limit,
        }
    finally:
        conn.close()


# Which lookup makes sense next from a given node kind, and why.
_PIVOTS = {
    "email": [("email", "email"), ("username", "username")],
    "username": [("username", "username"), ("email", "email")],
    "phone": [("phone", "phone")],
    "name": [("name", "name")],
    "domain": [("domain", "domain"), ("email", "domain")],
    "ip": [("ip", "ip")],
}


def suggestions(nid: str, db_path: str | None = None) -> list[dict[str, str]]:
    """Next pivots for a node, with the reason, so the UI can offer one click."""
    n = node(nid, db_path=db_path)
    if not n:
        return []
    out: list[dict[str, str]] = []
    for target_type, _ in _PIVOTS.get(n["kind"], []):
        out.append({
            "query": n["value"],
            "type": target_type,
            "reason": f"{n['kind']} -> {target_type} lookup",
        })
    if n["kind"] == "domain":
        out.append({"query": n["value"], "type": "domain", "reason": "certificate transparency, DNS, WHOIS"})
    if n["kind"] == "ip":
        out.append({"query": n["value"], "type": "ip", "reason": "ASN, netblock neighbours, reverse DNS"})
    return out


def recent(limit: int = 40, db_path: str | None = None) -> list[dict[str, Any]]:
    conn = _conn(db_path)
    try:
        rows = conn.execute(
            "SELECT * FROM nodes ORDER BY last_seen DESC LIMIT ?", (max(1, min(limit, 200)),)
        ).fetchall()
        return [_row_to_node(r) for r in rows]
    finally:
        conn.close()


def stats(db_path: str | None = None) -> dict[str, Any]:
    conn = _conn(db_path)
    try:
        nodes = conn.execute("SELECT COUNT(*) AS n FROM nodes").fetchone()["n"]
        edges = conn.execute("SELECT COUNT(*) AS n FROM edges").fetchone()["n"]
        by_kind = {
            r["kind"]: r["n"]
            for r in conn.execute("SELECT kind, COUNT(*) AS n FROM nodes GROUP BY kind ORDER BY n DESC")
        }
        return {"nodes": nodes, "edges": edges, "by_kind": by_kind}
    finally:
        conn.close()


def export(nid: str | None = None, depth: int = 2, db_path: str | None = None) -> dict[str, Any]:
    """JSON export of one neighbourhood, or of the whole graph when nid is None."""
    if nid:
        data = neighbours(nid, depth=depth, db_path=db_path)
        data["exported_at"] = _now()
        return data
    conn = _conn(db_path)
    try:
        nodes = [_row_to_node(r) for r in conn.execute("SELECT * FROM nodes").fetchall()]
        edges = [
            {"src": r["src"], "dst": r["dst"], "relation": r["relation"], "source": r["source"], "weight": r["weight"]}
            for r in conn.execute("SELECT * FROM edges").fetchall()
        ]
        return {"nodes": nodes, "edges": edges, "exported_at": _now()}
    finally:
        conn.close()


def clear(db_path: str | None = None) -> dict[str, int]:
    conn = _conn(db_path)
    try:
        n = conn.execute("DELETE FROM nodes").rowcount
        e = conn.execute("DELETE FROM edges").rowcount
        conn.commit()
        return {"nodes": n, "edges": e}
    finally:
        conn.close()
