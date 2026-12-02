# fingerprint/auth_linkedin.py — LinkedIn bot session/auth loader
# Loads LINKEDIN_EMAIL / LINKEDIN_PASSWORD from .env via auth_loader.
# If credentials missing, skips gracefully (no fabricated data).

from __future__ import annotations

import json
import os
from pathlib import Path

from fingerprint.auth_loader import load_auth_tokens

# Where a session cookie/state file could live (optional persistence)
_SESSION_FILE = Path(__file__).resolve().parent.parent / ".linkedin_session_cookies.json"
_STATE_FILE = Path(__file__).resolve().parent.parent / ".linkedin_state.json"


def load_linkedin_credentials() -> dict[str, str]:
    """Load LINKEDIN_EMAIL / LINKEDIN_PASSWORD from .env (via auth_loader) or env."""
    tokens = load_auth_tokens()
    result: dict[str, str] = {}
    email = tokens.get("LINKEDIN_EMAIL", "").strip()
    password = tokens.get("LINKEDIN_PASSWORD", "").strip()
    # Fallback to direct env (same mechanism auth_loader uses)
    if not email:
        email = os.getenv("LINKEDIN_EMAIL", "").strip()
    if not password:
        password = os.getenv("LINKEDIN_PASSWORD", "").strip()
    if email:
        result["LINKEDIN_EMAIL"] = email
    if password:
        result["LINKEDIN_PASSWORD"] = password
    return result


def get_session_cookies() -> list[dict]:
    """Return stored session cookies for LinkedIn, or empty list if none."""
    if _SESSION_FILE.exists():
        try:
            data = json.loads(_SESSION_FILE.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return data
        except Exception:
            pass
    return []


def load_linkedin_session() -> list[dict]:
    """Alias for get_session_cookies — used by tier2._render_session."""
    return get_session_cookies()


def has_linkedin_auth() -> bool:
    """True if at least LINKEDIN_EMAIL is present."""
    creds = load_linkedin_credentials()
    return bool(creds.get("LINKEDIN_EMAIL"))
