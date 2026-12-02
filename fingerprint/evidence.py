"""Provenance surfacing for search results.

Every scalar value a platform reports gets a receipt: source, confidence,
fetch time and expiry. Exports and the evidence bundle can then prove where
each field came from and when it turns stale.

SOURCE_CONFIDENCE maps platform_id -> "high" | "medium" | "low":
  high   - direct authoritative sources (domain_data whois/tls, address)
  medium - third-party aggregators (ip_lookup, spotify, microsoft, email)
  low    - inference / heuristics (people, twitter_email, handle guesses)

Stale windows: 7 days for IP geolocation / trust scores, 365 days for
WHOIS / certs, 30 days default. Nested dicts/lists in profile.extra are
stamped at the parent key only - the shape is never exploded.
"""

from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone
from typing import Any

SOURCE_CONFIDENCE: dict[str, str] = {
    "domain_data": "high",
    "address": "high",
    "ip_lookup": "medium",
    "spotify": "medium",
    "microsoft": "medium",
    "email": "medium",
    "people": "low",
    "twitter_email": "low",
}

STALE_DAYS_IP_TRUST = 7
STALE_DAYS_WHOIS_CERT = 365
STALE_DAYS_DEFAULT = 30

_IP_TRUST_PLATFORMS = {"ip_lookup"}
_WHOIS_CERT_PLATFORMS = {"domain_data"}
_DEFAULT_CONFIDENCE = "medium"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _stale_after(fetched_at: str, days: int) -> str:
    base = datetime.fromisoformat(fetched_at)
    return (base + timedelta(days=max(0, days))).isoformat(timespec="seconds")


def _stale_window(platform_id: str) -> int:
    if platform_id in _IP_TRUST_PLATFORMS:
        return STALE_DAYS_IP_TRUST
    if platform_id in _WHOIS_CERT_PLATFORMS:
        return STALE_DAYS_WHOIS_CERT
    return STALE_DAYS_DEFAULT


def _confidence(platform_id: str | None) -> str:
    if platform_id is None:
        return _DEFAULT_CONFIDENCE
    return SOURCE_CONFIDENCE.get(platform_id, _DEFAULT_CONFIDENCE)


def _profile_items(profile: dict[str, Any]) -> list[tuple[str, Any]]:
    """Scalar profile fields only; nested values stay under their parent key."""
    items: list[tuple[str, Any]] = []
    for key, value in profile.items():
        if key == "extra" or isinstance(value, (dict, list)):
            continue
        items.append((key, value))
    return items


def stamp_result(result: dict[str, Any], fetched_at: str | None = None) -> dict[str, Any]:
    """Copy *result* and attach ``_provenance`` receipts for every stamped field.

    Covers every scalar in ``profile`` and ``profile.extra``, plus top-level
    ``profile_url`` and ``error``. Returns a deep copy - the input is untouched.
    """
    stamped = copy.deepcopy(result)
    fetched_at = fetched_at or _now()
    platform_id = stamped.get("platform_id")
    confidence = _confidence(platform_id)
    source = str(platform_id) if platform_id is not None else ""
    window = _stale_window(platform_id or "")

    def receipt() -> dict[str, Any]:
        return {
            "source": source,
            "confidence": confidence,
            "fetched_at": fetched_at,
            "stale_after": _stale_after(fetched_at, window),
        }

    provenance: dict[str, dict[str, Any]] = {}

    profile = stamped.get("profile")
    if isinstance(profile, dict):
        for key, _value in _profile_items(profile):
            provenance[key] = receipt()
        extra = profile.get("extra")
        if isinstance(extra, dict):
            for key in extra:
                provenance[f"extra.{key}"] = receipt()

    if stamped.get("profile_url"):
        provenance["profile_url"] = receipt()
    if stamped.get("error"):
        provenance["error"] = receipt()

    stamped["_provenance"] = provenance
    return stamped


def mark_stale(payload: dict[str, Any], now: str | None = None) -> dict[str, Any]:
    """Return *payload* with ``_stale``: fields whose expiry has passed."""
    out = copy.copy(payload)
    now = now or _now()
    try:
        now_dt = datetime.fromisoformat(now)
    except ValueError:
        now_dt = datetime.now(timezone.utc)

    stale: list[str] = []
    for field, rcpt in (payload.get("_provenance") or {}).items():
        raw = rcpt.get("stale_after")
        if not raw:
            continue
        try:
            if datetime.fromisoformat(raw) < now_dt:
                stale.append(field)
        except ValueError:
            continue
    out["_stale"] = sorted(stale)
    return out


def summarise(results: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate provenance across stamped results.

    {\"fields\", \"by_confidence\", \"stale\", \"sources\":[
      {\"source\",\"fields\",\"confidence\"}]}.
    """
    fields = 0
    by_confidence: dict[str, int] = {}
    stale = 0
    sources: dict[str, dict[str, Any]] = {}
    now = datetime.now(timezone.utc)

    for result in results:
        prov = result.get("_provenance") or {}
        fields += len(prov)
        for _field, rcpt in prov.items():
            conf = rcpt.get("confidence", "unknown")
            by_confidence[conf] = by_confidence.get(conf, 0) + 1
            src = rcpt.get("source") or "unknown"
            entry = sources.setdefault(
                src, {"source": src, "fields": 0, "confidence": conf}
            )
            entry["fields"] += 1
            raw = rcpt.get("stale_after")
            if raw:
                try:
                    if datetime.fromisoformat(raw) < now:
                        stale += 1
                except ValueError:
                    pass

    return {
        "fields": fields,
        "by_confidence": by_confidence,
        "stale": stale,
        "sources": sorted(sources.values(), key=lambda s: s["source"]),
    }


def attach_to_bundle(entities: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Stamp every entity; returns a same-length list for report.py."""
    return [stamp_result(e) for e in entities]
