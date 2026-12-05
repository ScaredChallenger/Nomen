"""Shared constants for the NOMEN fingerprint package.

Defined at the package top level (not inside a deeper submodule) so any module
can import them without circular dependencies or duplicated values.
"""

from __future__ import annotations

import sys as _sys
from pathlib import Path

# --- Paths

# In a PyInstaller one-file build the package lives under sys._MEIPASS; anchor
# templates/static there so the frozen app finds its assets.
if getattr(_sys, "frozen", False):
    APP_DIR = Path(getattr(_sys, "_MEIPASS", Path(__file__).parent)) / "fingerprint" / "web"
else:
    APP_DIR = Path(__file__).resolve().parent / "web"
TEMPLATES_DIR = APP_DIR / "templates"
STATIC_DIR = APP_DIR / "static"

ROOT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT_DIR / "data"

# --- Web app constants

USER_AGENT = "Nomen/0.1 (self-hosted identity intelligence)"

DEFAULT_TIMEOUT = 15.0
DEFAULT_HTTP_TIMEOUT = 10.0
