"""Watchlist alerts — ntfy + generic webhook delivery with dedupe and dry-run.

config()              -> current alert config from data/alerts.json
save_config(patch)    -> merge + persist ntfy_topic/webhook_url/enabled, return new config
build_message(run)    -> short text block describing one target diff
notify(run)           -> {"sent":[channels],"skipped":[reasons],"error"?}
notify_many(runs)     -> aggregate notify over many runs

Dedupe: data/alerts_state.json remembers (target_id, sha256 of changes) so the same
diff is not sent twice in a row. A run with no changes produces no message.
No configured channel -> skipped, never an error. Network failures are captured,
not raised.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import httpx

from fingerprint.constants import USER_AGENT, DEFAULT_HTTP_TIMEOUT

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DATA.mkdir(parents=True, exist_ok=True)
CONFIG_PATH = DATA / "alerts.json"
STATE_PATH = DATA / "alerts_state.json"

NTFX_BASE = "https://ntfy.sh"


def _ts() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def _save_json(path: Path, value) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def config() -> dict:
    data = _load_json(CONFIG_PATH, {})
    return {
        "ntfy_topic": data.get("ntfy_topic"),
        "webhook_url": data.get("webhook_url"),
        "enabled": bool(data.get("enabled", False)),
        "interval_hours": float(data.get("interval_hours") or 0),
    }


_TOPIC_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def save_config(patch: dict) -> dict:
    # Merge onto the current config: only keys present in the patch change, so a
    # partial update never wipes the other channel. Values are coerced and
    # validated before persisting — a bad webhook must not reach notify().
    current = _load_json(CONFIG_PATH, {})

    if "ntfy_topic" in patch:
        ntfy = str(patch.get("ntfy_topic") or "").strip() or None
        if ntfy and "://" in ntfy:
            if not ntfy.lower().startswith(("http://", "https://")):
                raise ValueError("ntfy_topic URL must be http(s)")
        elif ntfy and not _TOPIC_RE.fullmatch(ntfy):
            raise ValueError("ntfy_topic must be 1-64 chars of A-Za-z0-9_- or an http(s) URL")
        current["ntfy_topic"] = ntfy

    if "webhook_url" in patch:
        webhook = str(patch.get("webhook_url") or "").strip() or None
        if webhook and not webhook.lower().startswith(("http://", "https://")):
            raise ValueError("webhook_url must be http(s)")
        current["webhook_url"] = webhook

    if "enabled" in patch:
        current["enabled"] = bool(patch.get("enabled"))

    if "interval_hours" in patch:
        try:
            iv = float(patch.get("interval_hours") or 0)
        except (TypeError, ValueError):
            raise ValueError("interval_hours must be a number")
        if iv < 0:
            raise ValueError("interval_hours must be >= 0")
        current["interval_hours"] = iv

    _save_json(CONFIG_PATH, current)
    return config()


def _changes_hash(run: dict) -> str:
    changes = run.get("changes") or {}
    canonical = json.dumps(changes, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _dedupe_key(run: dict) -> str:
    return f"{run.get('target_id')}:{_changes_hash(run)}"


def _state_get(key: str):
    state = _load_json(STATE_PATH, {})
    return state.get(key)


def _state_put(key: str, value: str) -> None:
    state = _load_json(STATE_PATH, {})
    state[key] = value
    _save_json(STATE_PATH, state)


def build_message(run: dict) -> str:
    """One short text block for one target diff."""
    query = run.get("query", "?")
    target_id = run.get("target_id")
    run_at = run.get("run_at", "?")
    hits = run.get("hits", 0)
    total = run.get("total", 0)
    first_run = bool(run.get("first_run", False))
    changes = run.get("changes") or {}
    lines = [
        f"watchlist alert: target {target_id} ({query})",
        f"run_at: {run_at}  hits: {hits}/{total}  first_run: {first_run}",
        "changes:",
    ]
    for section in ("added", "removed", "changed"):
        ids = changes.get(section) or []
        lines.append(f"  {section}: " + (", ".join(ids) if ids else "—"))
    return "\n".join(lines)


def _post(url: str, payload: dict) -> None:
    httpx.post(url, json=payload, timeout=DEFAULT_HTTP_TIMEOUT, headers={"User-Agent": USER_AGENT})


def notify(run: dict, dry_run: bool = False) -> dict:
    sent: list[str] = []
    skipped: list[str] = []
    cfg = config()
    if not cfg.get("enabled"):
        skipped.append("alerts disabled")
        return {"sent": sent, "skipped": skipped}
    changes = run.get("changes") or {}
    if not any(changes.values()):
        skipped.append("no changes")
        return {"sent": sent, "skipped": skipped}
    key = _dedupe_key(run)
    digest = _changes_hash(run)
    if _state_get(key) == digest:
        skipped.append("duplicate diff")
        return {"sent": sent, "skipped": skipped}

    message = build_message(run)
    payload = {
        "target_id": run.get("target_id"),
        "query": run.get("query"),
        "run_at": run.get("run_at"),
        "changes": changes,
        "message": message,
    }

    ntfy_topic = cfg.get("ntfy_topic")
    if ntfy_topic:
        if dry_run:
            print(f"DRY-RUN ntfy {ntfy_topic}:\n{message}")
        else:
            try:
                _post(f"{NTFX_BASE}/{ntfy_topic}", payload)
            except Exception as exc:  # fail soft: never raise on egress
                return {"sent": sent, "skipped": skipped,
                        "error": f"ntfy: {type(exc).__name__}: {exc}"}
        sent.append("ntfy")

    webhook_url = cfg.get("webhook_url")
    if webhook_url:
        if dry_run:
            print(f"DRY-RUN webhook {webhook_url}:\n{message}")
        else:
            try:
                _post(webhook_url, payload)
            except Exception as exc:
                return {"sent": sent, "skipped": skipped,
                        "error": f"webhook: {type(exc).__name__}: {exc}"}
        sent.append("webhook")

    if not dry_run:
        _state_put(key, digest)
    return {"sent": sent, "skipped": skipped}


def notify_many(runs: list[dict], dry_run: bool = False) -> dict:
    results: list[dict] = []
    total_sent = total_skipped = 0
    for run in runs:
        res = notify(run, dry_run=dry_run)
        results.append({"target_id": run.get("target_id"), **res})
        total_sent += len(res.get("sent", []))
        total_skipped += len(res.get("skipped", []))
    return {"results": results, "sent": total_sent, "skipped": total_skipped}
