"""Lane B — egress routing.

EgressRouter turns the OPSEC ledger in fingerprint/opsec.py into a
per-request control surface:

- proxy_for(url) -> proxy url for the URL's source tag, or None.
- note_response(url, status) -> burn dict on the second 403/429 for the same
  (identity, host), else None. identity is the proxy url in use or "direct".
- last() -> {"identity", "source", "status", "burned"} for the last response.
- source_tag_for(url) -> "github", "reddit", ... else the hostname.

Burns and the proxy pool live in EgressManager (data/opsec.db,
data/egress.json). No proxy is ever contacted by this module.
"""

from __future__ import annotations

from urllib.parse import urlparse

from fingerprint.opsec import EgressManager

_SOURCE_TAGS = {
    "github.com": "github",
    "api.github.com": "github",
    "reddit.com": "reddit",
    "www.reddit.com": "reddit",
    "oauth.reddit.com": "reddit",
    "linkedin.com": "linkedin",
    "www.linkedin.com": "linkedin",
}

BURN_STATUSES = (403, 429)
BURN_THRESHOLD = 2


def source_tag_for(url: str) -> str:
    """Source tag for a URL: known platform tag, else the hostname."""
    try:
        host = urlparse(url).hostname or ""
    except ValueError:
        host = ""
    return _SOURCE_TAGS.get(host.lower(), host.lower())


class EgressRouter:
    """Per-request egress routing with burn detection."""

    def __init__(self, config_path: str | None = None, db_path: str | None = None) -> None:
        self._manager = EgressManager(db_path=db_path, config_path=config_path)
        self._counts: dict[tuple[str, str], int] = {}
        self._last: dict = {
            "identity": None,
            "source": None,
            "status": None,
            "burned": False,
        }

    @property
    def manager(self) -> EgressManager:
        return self._manager

    def reload(self) -> list[dict]:
        """Re-read the proxy pool after the operator edits it."""
        return self._manager.reload()

    def proxies(self) -> list[dict]:
        return self._manager.proxies()

    def proxy_for(self, url: str) -> str | None:
        """Proxy url for the URL's source tag, or None when the pool has no match."""
        picked = self._manager.pick(source_tag_for(url))
        return picked.get("proxy")

    def is_burned_for_host(self, host: str) -> bool:
        """True when the identity this host would use is burned for it.

        Keyed on the *source tag* (not the raw host) so a burn recorded from
        ``api.github.com`` also stops a later probe aimed at ``github.com``.
        """
        proxy = self.proxy_for(f"https://{host}")
        identity = proxy if proxy else "direct"
        return self._manager.is_burned(identity, source_tag_for(f"https://{host}"))

    def note_response(self, url: str, status: int) -> dict | None:
        """Record a response status; return a burn dict when a burn fires.

        Burns are keyed on the source tag so the same platform's many hosts
        (api., www., old.) share one identity.
        """
        proxy = self.proxy_for(url)
        identity = proxy if proxy else "direct"
        host = urlparse(url).hostname or ""
        tag = source_tag_for(url)

        if status in BURN_STATUSES:
            key = (identity, tag)
            count = self._counts.get(key, 0) + 1
            self._counts[key] = count
            if count >= BURN_THRESHOLD:
                self._counts[key] = 0
                burn = self._manager.record_burn(identity, tag, f"http_{status} ({host})")
                self._last = {
                    "identity": identity,
                    "source": tag,
                    "status": status,
                    "burned": True,
                }
                return burn

        self._last = {
            "identity": identity,
            "source": tag,
            "status": status,
            "burned": False,
        }
        return None

    def last(self) -> dict:
        return dict(self._last)
