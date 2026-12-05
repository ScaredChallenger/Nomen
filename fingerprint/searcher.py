"""Search orchestrator — fan-out, concurrency, streaming."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any, AsyncIterator
from urllib.parse import urlparse

from fingerprint.client import FingerprintClient
from fingerprint.models import Platform, SearchJob, SearchResult
from fingerprint.registry import get_checker_class


class Searcher:
    """Orchestrates parallel searches across all registered platform checkers.

    Usage:

        async with Searcher() as s:
            async for result in s.search("taylorswift"):
                print(result)
    """

    def __init__(
        self,
        concurrency: int = 15,
        timeout: float = 15.0,
        rate_limit_delay: float = 0.1,
        platforms: list[str] | None = None,
        client: FingerprintClient | None = None,
        query_type: str = "username",
    ) -> None:
        self._concurrency = concurrency
        self._timeout = timeout
        self._rate_limit_delay = rate_limit_delay
        self._platform_ids = platforms
        self._client = client
        self._semaphore: asyncio.Semaphore | None = None
        self._job: SearchJob | None = None
        self._query_type = query_type

    async def __aenter__(self) -> Searcher:
        self._semaphore = asyncio.Semaphore(self._concurrency)
        return self

    async def __aexit__(self, *args: Any) -> None:
        if self._client and hasattr(self._client, "close"):
            await self._client.close()
        self._job = None

    def _platforms_to_run(self) -> list[Platform]:
        """Return the list of platforms to search — filtered by query type."""
        from fingerprint.registry import (
            PLATFORMS,
            TIER1_PLATFORM_IDS,
            TIER2_PLATFORM_IDS,
        )

        # Query-type-specific paths: email and phone each run their own checkers.
        if self._query_type == "email":
            from fingerprint.registry import EMAIL_PROBE_PLATFORM_IDS
            # Email tab: 13 per-platform email-probing checkers + the aggregate
            # Email Lookup card (Gravatar, HIBP, Dehashed, Clearbit, domain, Gmail,
            # Grammarly) so the dashboard can render the aggregate 3-column card.
            return [p for p in PLATFORMS if p.id in (set(EMAIL_PROBE_PLATFORM_IDS) | {"email"})]
        if self._query_type == "phone":
            return [p for p in PLATFORMS if p.id == "phone"]
        if self._query_type in ("name", "people"):
            return [p for p in PLATFORMS if p.id == "people"]
        if self._query_type in ("address", "map"):
            return [p for p in PLATFORMS if p.id == "address"]
        if self._query_type in ("domain", "data"):
            return [p for p in PLATFORMS if p.id == "domain_data"]
        if self._query_type in ("ip", "ip_lookup", "ipaddress"):
            return [p for p in PLATFORMS if p.id == "ip_lookup"]

        if self._platform_ids:
            return [p for p in PLATFORMS if p.id in self._platform_ids]
        # Default (username): all Tier 1 + Tier 2 except query-type-specific checkers
        # (email/phone aggregate checkers would only emit "missing @" / "not a phone"
        #  errors on a username query — skip them so the stream stays clean).
        query_specific = {"email", "phone", "people", "address", "domain_data", "ip_lookup"}
        return [
            p for p in PLATFORMS
            if p.id in (TIER1_PLATFORM_IDS | TIER2_PLATFORM_IDS) and p.id not in query_specific
        ]

    async def search(self, query: str) -> AsyncIterator[SearchResult]:
        """Run a search and yield results as they complete (unordered, in-completion order).

        Results are yielded as soon as each checker finishes, so faster platforms
        appear first. The caller can collect them and sort by latency if desired.
        """
        self._job = SearchJob(
            query=query,
            query_type=self._query_type,
            started_at=datetime.now(timezone.utc).isoformat(),
        )

        platforms = self._platforms_to_run()
        if not platforms:
            return

        tasks: list[asyncio.Task[SearchResult]] = []
        for platform in platforms:
            checker_cls = get_checker_class(platform.id)
            checker = checker_cls(client=self._client, timeout=self._timeout)
            task = asyncio.create_task(self._run_checker(checker, platform, query))
            tasks.append(task)

        # Yield results as they complete
        for task in asyncio.as_completed(tasks):
            result = await task
            self._job.results.append(result)
            yield result

        self._job.completed_at = datetime.now(timezone.utc).isoformat()
        # Wall clock across the whole sweep. The old "max latency - min latency"
        # reported 0ms whenever one checker answered, which is most non-username
        # searches.
        start_ts = datetime.fromisoformat(self._job.started_at)
        end_ts = datetime.fromisoformat(self._job.completed_at)
        self._job.duration_ms = (end_ts - start_ts).total_seconds() * 1000.0

    async def search_blocking(self, query: str) -> SearchJob:
        """Run a search and return the full SearchJob when done.

        Results are stored in job.results. Call hits/misses on the job.
        """
        async for _ in self.search(query):
            pass
        return self._job

    @staticmethod
    def _platform_host(platform: Platform) -> str:
        """Stable host for a platform, derived from its url_pattern.

        Strips the scheme and any leading ``{identifier}.`` labels so that
        ``https://{identifier}.carrd.co`` -> ``carrd.co`` and
        ``https://github.com/{identifier}`` -> ``github.com``.
        """
        try:
            host = urlparse(platform.url_pattern).hostname or ""
        except ValueError:
            return ""
        host = host.split("/")[0]
        while "." in host and host.split(".", 1)[0].startswith("{"):
            host = host.split(".", 1)[1]
        return host

    async def _run_checker(
        self, checker: Any, platform: Platform, query: str
    ) -> SearchResult:
        # A burned source is skipped before it is touched again: the operator
        # already saw two 403/429s from this host for this identity, so a third
        # request only spends egress and deepens the ban.
        host = self._platform_host(platform)
        if host and self._client is not None and self._client.is_burned(host):
            return SearchResult(
                platform_id=platform.id,
                platform_name=platform.name,
                exists=False,
                error="egress burned — skipped",
            )
        async with self._semaphore:
            import time as _time

            start = _time.monotonic()
            try:
                if self._rate_limit_delay:
                    await asyncio.sleep(self._rate_limit_delay)
                result = await checker.check(query)
            except Exception as e:
                result = SearchResult(
                    platform_id=platform.id,
                    platform_name=platform.name,
                    exists=False,
                    error=f"Checker error: {e!r}",
                )
            result.latency_ms = (_time.monotonic() - start) * 1000
            return result
