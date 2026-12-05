"""Shared HTTP client for Fingerprint checkers."""

from __future__ import annotations

import asyncio
import ipaddress
from typing import Any

import httpx

from fingerprint.constants import DEFAULT_TIMEOUT
from fingerprint.egress_router import EgressRouter

USER_AGENT = "Fingerprint/0.1.0 (personal OSINT tool; contact: researcher@example.com)"

DEFAULT_RETRIES = 2


def is_private_target(host: str) -> bool:
    """True when *host* is a private/reserved/loopback address that must not be
    probed outbound (SSRF guard). Accepts a literal IP or a hostname; hostnames
    that cannot be parsed as IPs are treated as non-private (callers that resolve
    hostnames should re-check the resolved address)."""
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
    )


class FingerprintClient:
    """Shared httpx client with sensible defaults for platform checking.

    - Pooled connections
    - Reasonable timeout
    - Retry on transient errors
    - Common user agent
    """

    def __init__(
        self,
        timeout: float = DEFAULT_TIMEOUT,
        retries: int = DEFAULT_RETRIES,
        follow_redirects: bool = True,
        proxies: str | None = None,
        egress: EgressRouter | None = None,
    ) -> None:
        self._timeout = timeout
        self._retries = retries
        self._proxies = proxies
        self._egress = egress
        self._client: httpx.AsyncClient | None = None
        self.last_egress: dict | None = None

    def _effective_router(self) -> EgressRouter | None:
        return self._egress if self._egress is not None else _DEFAULT_ROUTER

    async def _get_client(self, proxy: str | None = None) -> httpx.AsyncClient:
        if proxy is None:
            # Pooled path: byte-identical to before egress existed.
            if self._client is None or self._client.is_closed:
                limits = httpx.Limits(max_connections=50, max_keepalive_connections=20)
                if self._proxies:
                    transport = httpx.AsyncHTTPTransport(proxy=self._proxies)
                    self._client = httpx.AsyncClient(
                        timeout=httpx.Timeout(self._timeout, connect=5.0),
                        follow_redirects=True,
                        limits=limits,
                        headers={"User-Agent": USER_AGENT},
                        transport=transport,
                    )
                else:
                    self._client = httpx.AsyncClient(
                        timeout=httpx.Timeout(self._timeout, connect=5.0),
                        follow_redirects=True,
                        limits=limits,
                        headers={"User-Agent": USER_AGENT},
                    )
            return self._client
        # Egress path: short-lived client so the proxy follows each URL.
        limits = httpx.Limits(max_connections=50, max_keepalive_connections=20)
        return httpx.AsyncClient(
            timeout=httpx.Timeout(self._timeout, connect=5.0),
            follow_redirects=True,
            limits=limits,
            headers={"User-Agent": USER_AGENT},
            proxy=proxy,
        )

    async def _request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        """One request attempt.

        With an egress router, proxy_for(url) is honoured per request through
        a short-lived client; without one this is the pooled client as before.
        """
        router = self._effective_router()
        proxy = router.proxy_for(url) if router is not None else None
        if proxy is None:
            client = await self._get_client()
            try:
                return await client.request(method, url, **kwargs)
            finally:
                pass  # pooled client stays open
        client = await self._get_client(proxy)
        try:
            return await client.request(method, url, **kwargs)
        finally:
            await client.aclose()

    def is_burned(self, host: str) -> bool:
        """True when this host is burned for the identity it would leave from.

        Used by the searcher to skip a platform instead of hammering a source
        that already 403/429'd twice.
        """
        router = self._effective_router()
        return bool(router is not None and router.is_burned_for_host(host))

    async def get(self, url: str, **kwargs: Any) -> httpx.Response:
        """GET with retry on transient errors."""
        last_error: Exception | None = None
        router = self._effective_router()
        for attempt in range(1 + self._retries):
            try:
                resp = await self._request("GET", url, **kwargs)
                if router is not None:
                    router.note_response(url, resp.status_code)
                    self.last_egress = router.last()
                resp.raise_for_status()
                return resp
            except httpx.HTTPStatusError as e:
                if router is not None and e.response is not None:
                    router.note_response(url, e.response.status_code)
                    self.last_egress = router.last()
                if e.response is not None and e.response.status_code == 429:
                    last_error = e
                    await asyncio.sleep(2 ** attempt)
                    continue
                raise
            except (httpx.NetworkError, httpx.TimeoutException) as e:
                last_error = e
                if attempt < self._retries:
                    await asyncio.sleep(2 ** attempt)
                else:
                    raise
        if last_error:
            raise last_error
        raise RuntimeError("Unexpected retry loop exit")

    async def head(self, url: str, **kwargs: Any) -> httpx.Response:
        """HEAD request with retry."""
        last_error: Exception | None = None
        for attempt in range(1 + self._retries):
            try:
                client = await self._get_client()
                resp = await client.head(url, **kwargs)
                return resp
            except (httpx.NetworkError, httpx.TimeoutException) as e:
                last_error = e
                if attempt < self._retries:
                    await asyncio.sleep(2 ** attempt)
                else:
                    raise
        if last_error:
            raise last_error
        raise RuntimeError("Unexpected retry loop exit")

    async def get_raw(self, url: str, **kwargs: Any) -> httpx.Response:
        """GET without raising on 4xx — return the response for status inspection.

        Used by checkers that need to distinguish 404 from other statuses.
        """
        last_error: Exception | None = None
        router = self._effective_router()
        for attempt in range(1 + self._retries):
            try:
                resp = await self._request("GET", url, **kwargs)
                if router is not None:
                    router.note_response(url, resp.status_code)
                    self.last_egress = router.last()
                return resp
            except (httpx.NetworkError, httpx.TimeoutException) as e:
                last_error = e
                if attempt < self._retries:
                    await asyncio.sleep(2 ** attempt)
                else:
                    raise
        if last_error:
            raise last_error
        raise RuntimeError("Unexpected retry loop exit")

    async def close(self) -> None:
        if self._client and not self._client.is_closed:
            await self._client.aclose()

    async def __aenter__(self) -> FingerprintClient:
        return self

    async def __aexit__(self, *args: Any) -> None:
        await self.close()


_DEFAULT_ROUTER: EgressRouter | None = None


def set_default_router(router: EgressRouter | None) -> None:
    """Install the router new_client() uses unless egress is passed explicitly."""
    global _DEFAULT_ROUTER
    _DEFAULT_ROUTER = router


def new_client(**kwargs: Any) -> FingerprintClient:
    """Factory for a fresh FingerprintClient.

    Honours the default router installed with set_default_router() unless an
    explicit egress= argument is given.
    """
    if "egress" not in kwargs and _DEFAULT_ROUTER is not None:
        kwargs = dict(kwargs)
        kwargs["egress"] = _DEFAULT_ROUTER
    return FingerprintClient(**kwargs)
