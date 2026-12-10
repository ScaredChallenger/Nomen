"""Lane D — OPSEC egress.

EgressManager picks proxies from a static pool in data/egress.json and never
contacts them. Burns (identity, target, reason, TTL) live in SQLite at
data/opsec.db; a burn stops counting once expires_at <= now.

Rows: burns(id, identity, target, reason, created_at, expires_at, cleared)
Timestamps: ISO 8601 UTC, seconds precision.

leak_warning risk is a heuristic from the configured pool only — no live
probing of the source, so accuracy is limited to "configured vs not".
"""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

DEFAULT_DB = "data/opsec.db"
DEFAULT_CONFIG = "data/egress.json"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class EgressManager:
    def __init__(self, db_path: str | None = None, config_path: str | None = None) -> None:
        self.db_path = Path(db_path or DEFAULT_DB)
        self.config_path = Path(config_path or DEFAULT_CONFIG)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._proxies = self._load_proxies()
        self._ensure_config()
        self._init_db()

    def reload(self) -> list[dict[str, Any]]:
        """Re-read the pool from disk so a proxy added at runtime takes effect."""
        self._proxies = self._load_proxies()
        return self._proxies

    def proxies(self) -> list[dict[str, Any]]:
        return list(self._proxies)

    def add_proxy(
        self, url: str, source_tags: list[str] | None = None, label: str = ""
    ) -> dict[str, Any]:
        """Add a proxy to data/egress.json. Dedupes by url."""
        url = (url or "").strip()
        if not url.lower().startswith(("http://", "https://", "socks5://", "socks5h://")):
            raise ValueError("proxy url must start with http://, https://, socks5:// or socks5h://")
        tags = [str(t).strip().lower() for t in (source_tags or []) if str(t).strip()]
        with self._lock:
            self._ensure_config()
            raw = self._read_config()
            pool = [p for p in raw.get("proxies", []) if isinstance(p, dict)]
            for existing in pool:
                if existing.get("url") == url:
                    existing["source_tags"] = tags
                    existing["label"] = label or existing.get("label", "")
                    break
            else:
                pool.append({"url": url, "source_tags": tags, "label": label})
            raw["proxies"] = pool
            with open(self.config_path, "w", encoding="utf-8") as fh:
                json.dump(raw, fh, indent=2)
            self._proxies = self._load_proxies()
        return {"url": url, "source_tags": tags, "label": label}

    def remove_proxy(self, url: str) -> bool:
        with self._lock:
            self._ensure_config()
            raw = self._read_config()
            before = len(raw.get("proxies", []))
            raw["proxies"] = [
                p for p in raw.get("proxies", [])
                if not (isinstance(p, dict) and p.get("url") == url)
            ]
            with open(self.config_path, "w", encoding="utf-8") as fh:
                json.dump(raw, fh, indent=2)
            self._proxies = self._load_proxies()
        return len(raw["proxies"]) != before

    def _read_config(self) -> dict[str, Any]:
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            return data if isinstance(data, dict) else {"proxies": []}
        except (OSError, ValueError):
            return {"proxies": []}

    def _load_proxies(self) -> list[dict[str, Any]]:
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return []
        raw = data.get("proxies", []) if isinstance(data, dict) else []
        return [
            p
            for p in raw
            if isinstance(p, dict) and isinstance(p.get("url"), str) and p["url"]
        ]

    def _ensure_config(self) -> None:
        if not self.config_path.exists():
            with open(self.config_path, "w", encoding="utf-8") as fh:
                json.dump({"proxies": []}, fh, indent=2)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        return conn

    def _init_db(self) -> None:
        # sqlite3's ``with conn`` commits but does NOT close: the connection
        # leaked here kept the db file locked on Windows (test_sqlite_wal).
        conn = self._connect()
        try:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS burns (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    identity TEXT NOT NULL,
                    target TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    cleared INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_burns_lookup "
                "ON burns(identity, target, cleared, expires_at)"
            )
            conn.commit()
        finally:
            conn.close()

    def status(self) -> dict[str, Any]:
        now = _now()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS total, "
                "COALESCE(SUM(CASE WHEN cleared = 0 AND expires_at > ? THEN 1 ELSE 0 END), 0) AS active"
                " FROM burns",
                (now,),
            ).fetchone()
        return {
            "proxies": len(self._proxies),
            "burns": int(row["total"]),
            "active": {"burns": int(row["active"])},
        }

    def pick(self, source: str) -> dict[str, Any]:
        if not self._proxies:
            return {"proxy": None, "reason": "no pool"}
        want = source.strip().lower()
        for proxy in self._proxies:
            tags = [str(t).lower() for t in (proxy.get("source_tags") or [])]
            if want and want in tags:
                return {"proxy": proxy["url"], "reason": "ok"}
        return {"proxy": None, "reason": "no match"}

    def record_burn(
        self, identity: str, target: str, reason: str, ttl_hours: int = 24
    ) -> dict[str, Any]:
        base = datetime.now(timezone.utc)
        created = base.isoformat(timespec="seconds")
        expires = (base + timedelta(hours=ttl_hours)).isoformat(timespec="seconds")
        with self._connect() as conn:
            # One live burn per (identity, target): re-recording refreshes the expiry
            # and the reason instead of stacking duplicate rows. History is kept only
            # as cleared rows, which stay for the audit trail.
            existing = conn.execute(
                "SELECT id FROM burns WHERE identity = ? AND target = ? AND cleared = 0"
                " ORDER BY id DESC LIMIT 1",
                (identity, target),
            ).fetchone()
            if existing:
                burn_id = int(existing["id"])
                conn.execute(
                    "UPDATE burns SET reason = ?, created_at = ?, expires_at = ? WHERE id = ?",
                    (reason, created, expires, burn_id),
                )
                conn.commit()
                updated = True
            else:
                cur = conn.execute(
                    "INSERT INTO burns (identity, target, reason, created_at, expires_at)"
                    " VALUES (?,?,?,?,?)",
                    (identity, target, reason, created, expires),
                )
                conn.commit()
                burn_id = int(cur.lastrowid)
                updated = False
        return {
            "id": burn_id,
            "identity": identity,
            "target": target,
            "reason": reason,
            "ttl_hours": int(ttl_hours),
            "created_at": created,
            "expires_at": expires,
            "updated": updated,
        }

    def is_burned(self, identity: str, target: str) -> bool:
        now = _now()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM burns WHERE identity = ? AND target = ?"
                " AND cleared = 0 AND expires_at > ? LIMIT 1",
                (identity, target, now),
            ).fetchone()
        return row is not None

    def burns(self, limit: int = 100) -> list[dict[str, Any]]:
        now = _now()
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, identity, target, reason, created_at, expires_at, cleared"
                " FROM burns ORDER BY id DESC LIMIT ?",
                (int(limit),),
            ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            out.append(
                {
                    "id": r["id"],
                    "identity": r["identity"],
                    "target": r["target"],
                    "reason": r["reason"],
                    "created_at": r["created_at"],
                    "expires_at": r["expires_at"],
                    "cleared": bool(r["cleared"]),
                    "expired": r["expires_at"] <= now,
                }
            )
        return out

    def clear_burn(self, burn_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM burns WHERE id = ?", (int(burn_id),))
            conn.commit()
        return cur.rowcount > 0


def leak_warning(source: str) -> dict[str, Any]:
    """Heuristic leak estimate for an egress source. No network call."""
    sees = ["client_ip", "user_agent"]
    mitigated = False
    try:
        with open(DEFAULT_CONFIG, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict):
            known = {
                str(p.get("url", "")).lower()
                for p in (data.get("proxies") or [])
                if isinstance(p, dict)
            }
            known |= {
                str(p.get("label", "")).lower()
                for p in (data.get("proxies") or [])
                if isinstance(p, dict)
            }
            mitigated = source.strip().lower() in known
    except (OSError, ValueError):
        mitigated = False

    key = source.strip().lower()
    if not key or key in {"direct", "none"}:
        risk = "high"
        note = "direct connection; target sees client_ip and user_agent"
    elif mitigated:
        risk = "low"
        note = "egress routed via configured proxy; target sees proxy, not client"
    else:
        risk = "medium"
        note = "no configured proxy for this source; target may see client_ip and user_agent"
    return {"source": source, "sees": sees, "risk": risk, "note": note}
