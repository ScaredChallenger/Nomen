"""Domain checker — DNS + HTTP HEAD. Fixed: imports asyncio at module level."""

from __future__ import annotations

import asyncio
import socket
from typing import Any

import httpx

from fingerprint.checkers.base import AbstractBaseChecker
from fingerprint.client import is_private_target
from fingerprint.models import ProfileFields, SearchResult

_WHOIS_AVAILABLE = False
try:
    import whois as _whois  # type: ignore[import-untyped]

    _WHOIS_AVAILABLE = True
except ImportError:
    pass


class DomainChecker(AbstractBaseChecker):
    platform_id = "domain"
    platform_name = "Domain"

    _TLDS = [".com", ".net", ".org", ".io", ".co"]

    async def check(self, identifier: str) -> SearchResult:
        results: dict[str, Any] = {
            "resolved": False,
            "http_status": None,
            "whois_registered": None,
            "whois_created": None,
            "whois_expiring": None,
            "registrar": None,
        }

        # Check each TLD
        for tld in self._TLDS:
            domain = f"{identifier}{tld}"
            resolved = await self._check_dns(domain)
            if resolved:
                results["resolved"] = True
                # HTTP HEAD
                status = await self._check_http(domain)
                results["http_status"] = status
                # Whois if available
                if _WHOIS_AVAILABLE:
                    w = self._whois_lookup(domain)
                    if w:
                        results["whois_registered"] = True
                        results["whois_created"] = w.get("creation_date")
                        results["whois_expiring"] = w.get("expiration_date")
                        results["registrar"] = w.get("registrar")
                break  # Found one, stop

        exists = results["resolved"]

        extra = {k: v for k, v in results.items() if v is not None}

        return SearchResult(
            platform_id=self.platform_id,
            platform_name=self.platform_name,
            exists=exists,
            profile=None if not exists else ProfileFields(
                extra=extra,
            ),
            profile_url=f"https://{identifier}.com" if results.get("resolved") else None,
        )

    async def _check_dns(self, domain: str) -> bool:
        """Check if domain resolves via DNS A/AAAA records."""
        if is_private_target(domain):
            return False
        try:
            resolved = await asyncio.to_thread(
                lambda: socket.gethostbyname(domain)
            )
            if is_private_target(resolved):
                return False
            return True
        except socket.gaierror:
            return False

    async def _check_http(self, domain: str) -> int | None:
        """HEAD request to check if domain serves HTTP."""
        url = f"https://{domain}"
        try:
            async with httpx.AsyncClient(timeout=5.0, follow_redirects=True) as c:
                resp = await c.head(url)
            return resp.status_code
        except Exception:
            try:
                async with httpx.AsyncClient(timeout=5.0, follow_redirects=True) as c:
                    resp = await c.get(url)
                return resp.status_code
            except Exception:
                return None

    def _whois_lookup(self, domain: str) -> dict[str, Any] | None:
        """Lightweight whois extraction."""
        if not _WHOIS_AVAILABLE:
            return None
        try:
            w = _whois.whois(domain)
            if w is None:
                return None
            data: dict[str, Any] = {}
            if hasattr(w, "creation_date") and w.creation_date:
                data["creation_date"] = str(w.creation_date)
            if hasattr(w, "expiration_date") and w.expiration_date:
                data["expiration_date"] = str(w.expiration_date)
            if hasattr(w, "registrar") and w.registrar:
                data["registrar"] = str(w.registrar)
            return data if data else None
        except Exception:
            return None
