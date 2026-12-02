"""Base checker protocol and shared utilities."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from fingerprint.client import FingerprintClient, new_client
from fingerprint.models import ProfileFields, SearchResult


class AbstractBaseChecker(ABC):
    """Interface every platform checker implements.

    Subclasses must set:
        platform_id: str   — registry ID (e.g. "github")
        platform_name: str — human-readable name (e.g. "GitHub")

    And implement:
        async def check(self, identifier: str) -> SearchResult
    """

    platform_id: str = ""
    platform_name: str = ""

    def __init__(self, client: FingerprintClient | None = None, timeout: float = 15.0) -> None:
        self._client = client or new_client()
        self._timeout = timeout

    async def close(self) -> None:
        if self._client and hasattr(self._client, "close"):
            await self._client.close()

    @abstractmethod
    async def check(self, identifier: str) -> SearchResult:
        """Check whether *identifier* exists on this platform.

        Returns a SearchResult with exists=True/False and any extracted fields.
        """
        ...

    async def get(self, url: str, **kwargs: Any) -> Any:
        """Shorthand for client.get_raw — returns the httpx.Response."""
        return await self._client.get_raw(url, timeout=self._timeout, **kwargs)

    async def get_text(self, url: str, **kwargs: Any) -> str:
        """GET and return response text."""
        resp = await self.get(url, **kwargs)
        resp.raise_for_status()
        return resp.text


# ---------------------------------------------------------------------------
# Shared field helpers
# ---------------------------------------------------------------------------

def _safe_int(value: str | None) -> int | None:
    """Parse an integer from a string, returning None on failure."""
    if not value:
        return None
    try:
        return int(value.replace(",", "").replace("+", "").strip())
    except (ValueError, AttributeError):
        return None


def _first_match(text: str, pattern: str, flags: int = 0) -> str | None:
    """Return the first regex match group, or None."""
    import re
    m = re.search(pattern, text, flags)
    return m.group(1).strip() if m else None


def _first_match_re(text: str, pattern: str) -> str | None:
    """Return the first regex match group, or None.\n    Wrapper around re.search for consistency with checker code.\n    """
    import re

    m = re.search(pattern, text)
    return m.group(1) if m else None
