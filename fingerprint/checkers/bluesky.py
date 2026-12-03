"""Bluesky checker — AT Protocol PDS API (fixed)."""

from __future__ import annotations

import asyncio
from typing import Any

import httpx

from fingerprint.checkers.base import AbstractBaseChecker, _safe_int
from fingerprint.constants import DEFAULT_HTTP_TIMEOUT
from fingerprint.models import ProfileFields, SearchResult


class BlueskyChecker(AbstractBaseChecker):
    platform_id = "bluesky"
    platform_name = "Bluesky"

    def __init__(self, client: Any = None, timeout: float = 15.0) -> None:
        super().__init__(client=client, timeout=timeout)
        # Cache: handle domain → PDS endpoint
        self._pds_cache: dict[str, str] = {}

    async def check(self, identifier: str) -> SearchResult:
        # Normalize: if identifier looks like a bare username (no dot), try .bsky.social
        handle = identifier
        if "." not in identifier:
            handle = f"{identifier}.bsky.social"

        pds = await self._resolve_pds(handle)
        if not pds:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                error="Could not resolve PDS for handle",
                profile_url=f"https://bsky.app/profile/{handle}",
            )

        return await self._query_pds(pds, handle)

    async def _resolve_pds(self, handle: str) -> str | None:
        domain = handle.split(".", 1)[-1] if "." in handle else handle

        if domain in self._pds_cache:
            cached = self._pds_cache[domain]
            if cached:
                return cached

        # Strategy 1: DNS TXT _atproto.{domain} (best, when DNS works)
        pds = await self._resolve_pds_dns(domain)
        if pds:
            self._pds_cache[domain] = pds
            return pds

        # Strategy 2: try the domain itself as a PDS (self-hosted PDSs)
        pds = await self._try_pds_endpoint(domain, handle)
        if pds:
            self._pds_cache[domain] = pds
            return pds

        # Strategy 3: for .bsky.social handles, use bsky.social PDS
        if domain.endswith(".bsky.social"):
            self._pds_cache[domain] = "https://bsky.social"
            return "https://bsky.social"

        # Strategy 4: try PLC directory to resolve handle → DID → PDS
        pds = await self._resolve_via_plc(handle)
        if pds:
            self._pds_cache[domain] = pds
            return pds

        # Last resort: try bsky.social PDS (might work for some handles)
        self._pds_cache[domain] = "https://bsky.social"
        return "https://bsky.social"

    async def _resolve_pds_dns(self, domain: str) -> str | None:
        """Resolve PDS via DNS TXT _atproto.{domain}.

        Returns PDS URL or None if DNS doesn't respond / record not found.
        """
        import dns.resolver
        import dns.exception

        try:
            answers = await asyncio.to_thread(
                lambda: dns.resolver.resolve(f"_atproto.{domain}", "TXT", lifetime=3)
            )
            for rdata in answers:
                txt = rdata.to_text().strip('"').strip("'")
                if txt.startswith("https://") or txt.startswith("at://"):
                    pds_url = txt.replace("at://", "https://").rstrip("/")
                    return pds_url
        except (dns.exception.DNSException, Exception):
            pass
        return None

    async def _try_pds_endpoint(self, domain: str, handle: str) -> str | None:
        """Try the domain itself as a PDS by querying server.describe.

        Many self-hosted PDSs serve the PDS on the same domain as the handle.
        """
        url = f"https://{domain}/xrpc/com.atproto.server.describe"
        try:
            async with httpx.AsyncClient(timeout=5.0, follow_redirects=True) as c:
                resp = await c.get(url)
            if resp.status_code == 200:
                data = resp.json()
                # server.describe returns {"did": "...", "hostname": "..."}
                # The PDS is at the same domain
                return f"https://{domain}"
        except Exception:
            pass
        return None

    async def _resolve_via_plc(self, handle: str) -> str | None:
        """Resolve handle → DID via PLC directory, then DID → PDS."""
        # Step 1: resolve handle to DID
        did = await self._resolve_handle_to_did(handle)
        if not did:
            return None

        # Step 2: resolve DID to PDS via DID document
        return await self._resolve_did_to_pds(did)

    async def _resolve_handle_to_did(self, handle: str) -> str | None:
        """Use PLC directory to resolve a handle to a DID."""
        url = "https://plc.directory/linear-ensure-record"
        payload = {"handle": handle}
        try:
            async with httpx.AsyncClient(timeout=5.0, follow_redirects=True) as c:
                resp = await c.post(url, json=payload)
            if resp.status_code == 200:
                data = resp.json()
                return data.get("did")
        except Exception:
            pass

        # Fallback: try the older resolveHandle endpoint on bsky.social
        # (works for .bsky.social handles even if DNS fails)
        if handle.endswith(".bsky.social"):
            try:
                async with httpx.AsyncClient(timeout=5.0) as c:
                    resp = await c.get(
                        "https://bsky.social/xrpc/com.atproto.identity.resolveHandle",
                        params={"handle": handle},
                    )
                if resp.status_code == 200:
                    data = resp.json()
                    return data.get("did")
            except Exception:
                pass

        return None

    async def _resolve_did_to_pds(self, did: str) -> str | None:
        """Resolve a DID to its PDS service endpoint."""
        # DID documents are available via PLC directory
        url = f"https://plc.directory/{did}"
        try:
            async with httpx.AsyncClient(timeout=5.0, follow_redirects=True) as c:
                resp = await c.get(url)
            if resp.status_code == 200:
                data = resp.json()
                # DID document has "service" array with PDS endpoint
                services = data.get("service", [])
                for svc in services:
                    if svc.get("type") == "AtprotoPersonalDataServer":
                        return svc.get("serviceEndpoint", "").rstrip("/")
                # Fallback: look for any service with a useful endpoint
                for svc in services:
                    endpoint = svc.get("serviceEndpoint", "")
                    if endpoint and endpoint.startswith("http"):
                        return endpoint.rstrip("/")
        except Exception:
            pass

        # Alternative: DID resolver via did.gov or other resolvers
        # For did:plc:..., the PLC directory is the source of truth
        return None

    async def _query_pds(self, pds: str, handle: str) -> SearchResult:
        url = f"{pds}/xrpc/com.atproto.actor.getProfile"
        params = {"handle": handle}

        try:
            async with httpx.AsyncClient(timeout=DEFAULT_HTTP_TIMEOUT, follow_redirects=True) as client:
                resp = await client.get(url, params=params)
        except httpx.HTTPError:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                error="PDS request failed",
                profile_url=f"https://bsky.app/profile/{handle}",
            )

        if resp.status_code != 200:
            # PDS returns error for non-existent handles
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                profile_url=f"https://bsky.app/profile/{handle}",
            )

        try:
            data = resp.json()
        except Exception:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=True,
                profile_url=f"https://bsky.app/profile/{handle}",
            )

        if "error" in data:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                profile_url=f"https://bsky.app/profile/{handle}",
            )

        return SearchResult(
            platform_id=self.platform_id,
            platform_name=self.platform_name,
            exists=True,
            profile_url=f"https://bsky.app/profile/{handle}",
            profile=ProfileFields(
                handle=data.get("handle"),
                did=data.get("did"),
                display_name=data.get("displayName"),
                bio=data.get("description"),
                avatar_url=data.get("avatar"),
                followers_count=_safe_int(str(data.get("followersCount"))),
                following_count=_safe_int(str(data.get("followingCount"))),
                created_at=data.get("createdAt"),
            ),
        )
