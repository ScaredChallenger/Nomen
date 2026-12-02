"""Provenance stamping — every value the tool reports carries its own receipt.

A number without a source and a timestamp is a rumour. This module is deliberately
tiny: one function that wraps a value in a small envelope, so exports and the
evidence bundle can prove where each field came from and when.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any


def _now() -> datetime:
    return datetime.now(timezone.utc)


def stamp(
    value: Any,
    source: str,
    confidence: str = "medium",
    stale_days: int = 30,
) -> dict[str, Any]:
    """Wrap *value* with its source, fetch time and expiry.

    confidence: "high" for a direct authoritative answer (registry WHOIS, TLS cert),
    "medium" for a third-party aggregator (geo APIs, CT mirrors), "low" for an
    inference (handle shape guesses).
    """
    if confidence not in ("high", "medium", "low"):
        raise ValueError("confidence must be high, medium or low")
    now = _now()
    return {
        "value": value,
        "source": source,
        "confidence": confidence,
        "fetched_at": now.isoformat(timespec="seconds"),
        "stale_after": (now + timedelta(days=max(0, stale_days))).isoformat(timespec="seconds"),
    }


def is_stale(field: dict[str, Any]) -> bool:
    """True when the field's own expiry has passed."""
    raw = field.get("stale_after")
    if not raw:
        return False
    try:
        return datetime.fromisoformat(raw) < _now()
    except ValueError:
        return False


def summarise(fields: list[dict[str, Any]]) -> dict[str, Any]:
    """Counts by confidence and the oldest fetch, for report headers."""
    by_conf: dict[str, int] = {}
    for f in fields:
        by_conf[f.get("confidence", "unknown")] = by_conf.get(f.get("confidence", "unknown"), 0) + 1
    stamps = sorted(f.get("fetched_at", "") for f in fields if f.get("fetched_at"))
    return {
        "fields": len(fields),
        "by_confidence": by_conf,
        "oldest_fetch": stamps[0] if stamps else None,
        "stale": sum(1 for f in fields if is_stale(f)),
    }
