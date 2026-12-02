"""Carrd checker — HTTP (username.carrd.co)."""

from __future__ import annotations

import re

from fingerprint.checkers.base import AbstractBaseChecker, _first_match
from fingerprint.models import ProfileFields, SearchResult


class CarrdChecker(AbstractBaseChecker):
    platform_id = "carrd"
    platform_name = "Carrd"

    async def check(self, identifier: str) -> SearchResult:
        url = f"https://{identifier}.carrd.co"
        resp = await self.get(url)

        text = resp.text

        # Non-existent: Carrd returns 404 or "This site is empty"
        if resp.status_code == 404 or "This site is empty" in text or "No site" in text:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                profile_url=url,
            )

        # Real page — extract what we can
        display_name = _first_match(text, r'<title>([^<]+)</title>')
        if not display_name:
            display_name = identifier

        avatar = _first_match(text, r'property="og:image"\s+content="([^"]+)"')

        bio = _first_match(text, r'<meta\s+name="description"\s+content="([^"]+)"')

        site_url = _first_match(text, r'<link\s+rel="canonical"\s+href="([^"]+)"')

        return SearchResult(
            platform_id=self.platform_id,
            platform_name=self.platform_name,
            exists=True,
            profile_url=site_url or url,
            profile=ProfileFields(
                display_name=display_name or identifier,
                avatar_url=avatar,
                bio=bio,
                website=site_url,
            ),
        )
