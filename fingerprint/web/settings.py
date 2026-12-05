"""Persisted dashboard settings (data/settings.json).

Self-hosted, so there is no account or plan: this file holds the few knobs an
operator actually wants — whether searches are logged, the default per-check
timeout and concurrency, and optional API keys for sources that need one.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from fingerprint.constants import DATA_DIR

SETTINGS_PATH = DATA_DIR / "settings.json"

DEFAULTS: dict[str, Any] = {
    "history_enabled": True,
    "graph_enabled": True,
    "timeout": 15.0,
    "concurrency": 15,
    "api_keys": {"hibp": "", "dehashed": "", "github": ""},
}


def _merge(base: dict[str, Any], over: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load_settings() -> dict[str, Any]:
    try:
        raw = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    except Exception:
        raw = {}
    return _merge(DEFAULTS, raw if isinstance(raw, dict) else {})


def _coerce(patch: dict[str, Any]) -> dict[str, Any]:
    """Clamp and type the values an operator can send, so a bad form cannot
    make every future search hang or crash."""
    out: dict[str, Any] = {}
    if "history_enabled" in patch:
        out["history_enabled"] = bool(patch["history_enabled"])
    if "graph_enabled" in patch:
        out["graph_enabled"] = bool(patch["graph_enabled"])
    if "timeout" in patch:
        try:
            out["timeout"] = min(120.0, max(3.0, float(patch["timeout"])))
        except (TypeError, ValueError):
            pass
    if "concurrency" in patch:
        try:
            out["concurrency"] = min(50, max(1, int(patch["concurrency"])))
        except (TypeError, ValueError):
            pass
    if isinstance(patch.get("api_keys"), dict):
        keys = {}
        for k in DEFAULTS["api_keys"]:
            v = patch["api_keys"].get(k)
            if isinstance(v, str):
                keys[k] = v.strip()[:200]
        out["api_keys"] = keys
    return out


def save_settings(patch: dict[str, Any]) -> dict[str, Any]:
    current = load_settings()
    merged = _merge(current, _coerce(patch))
    SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS_PATH.write_text(json.dumps(merged, indent=2) + "\n", encoding="utf-8")
    apply_env(merged)
    return merged


def apply_env(settings: dict[str, Any]) -> None:
    """Expose optional keys the checkers already look for in the environment."""
    gh = (settings.get("api_keys") or {}).get("github")
    if gh:
        os.environ["GITHUB_TOKEN"] = gh
    else:
        # clearing the field has to revoke the token, not leave the old one in
        # the environment for the rest of the process lifetime
        os.environ.pop("GITHUB_TOKEN", None)
