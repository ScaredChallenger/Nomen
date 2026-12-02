# Fingerprint Auth Token Loader — loads .env tokens into the web server environment
# Used by fingerprint/checkers/email.py (GMAIL_OAUTH_TOKEN, GRAMMARLY_API_KEY)

from __future__ import annotations

import os
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"
ENV_EXAMPLE = Path(__file__).resolve().parent.parent / ".env.example"


def load_auth_tokens() -> dict[str, str]:
    """Load GMAIL_OAUTH_TOKEN and GRAMMARLY_API_KEY from .env (if present) or environment.

    Priority:
        1. Existing environment variable (already set by .env load or vault)
        2. .env file (same directory as project root)
        3. Empty (stubs remain; no fabricated data)
    """
    tokens: dict[str, str] = {}

    # Try .env file first (if it exists — user creates from .env.example)
    env_path = ENV_FILE
    if env_path.exists():
        with open(env_path) as f:
            for line in f:
                line = line.split("#", 1)[0].strip()
                if not line or "=" not in line:
                    continue
                key, _, value = line.partition("=")
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                if key in ("GMAIL_OAUTH_TOKEN", "GRAMMARLY_API_KEY", "LINKEDIN_EMAIL", "LINKEDIN_PASSWORD") and value:
                    # Only set env if not already present (env overrides file)
                    if not os.getenv(key):
                        os.environ[key] = value
                        tokens[key] = value

    # Always read (even if .env missing — user may set env manually or via vault)
    gmail_token = os.getenv("GMAIL_OAUTH_TOKEN", "").strip()
    grammarly_token = os.getenv("GRAMMARLY_API_KEY", "").strip()

    if gmail_token:
        tokens["GMAIL_OAUTH_TOKEN"] = gmail_token
    if grammarly_token:
        tokens["GRAMMARLY_API_KEY"] = grammarly_token

    linkedin_email = os.getenv("LINKEDIN_EMAIL", "").strip()
    linkedin_password = os.getenv("LINKEDIN_PASSWORD", "").strip()
    if linkedin_email:
        tokens["LINKEDIN_EMAIL"] = linkedin_email
    if linkedin_password:
        tokens["LINKEDIN_PASSWORD"] = linkedin_password

    return tokens
