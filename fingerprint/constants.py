"""Shared constants for the NOMEN fingerprint package.

Defined at the package top level (not inside a deeper submodule) so any module
can import them without circular dependencies or duplicated values.
"""

from __future__ import annotations

USER_AGENT = "Nomen/0.1 (self-hosted identity intelligence)"

DEFAULT_TIMEOUT = 15.0
DEFAULT_HTTP_TIMEOUT = 10.0
