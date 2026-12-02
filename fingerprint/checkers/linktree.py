"""Linktree checker — HTTP."""

from __future__ import annotations

import re

from fingerprint.checkers.base import AbstractBaseChecker, _safe_int, _first_match
from fingerprint.models import ProfileFields, SearchResult


class LinktreeChecker(AbstractBaseChecker):
    platform_id = "linktree"
    platform_name = "Linktree"

    async def check(self, identifier: str) -> SearchResult:
        url = f"https://linktr.ee/{identifier}"
        resp = await self.get(url)

        text = resp.text

        # Non-existent: 404 or "Linktree could not find this page"
        if "404" in text and ("Linktree" in text or "page not found" in text.lower()):
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                profile_url=url,
            )

        # Real profile — extract fields
        display_name = _first_match(text, r'<title>([^<]+)</title>')
        if display_name and " | Linktree" in display_name:
            display_name = display_name.replace(" | Linktree", "").strip()
        if not display_name:
            display_name = _first_match(text, r'"name":"([^"]+)"')
        if not display_name:
            display_name = identifier

        avatar = _first_match(text, r'property="og:image"\s+content="([^"]+)"')
        if not avatar:
            avatar = _first_match(text, r'"avatar_url":"([^"]+)"')

        bio = _first_match(text, r'"bio":"([^"]+)"')
        if not bio:
            bio = _first_match(text, r'<p[^>]*class="[^"]*bio[^"]*"[^>]*>([^<]+)</p>')

        link_count = _safe_int(_first_match(text, r'"link_count":\s*(\d+)'))
        follower_count = _safe_int(_first_match(text, r'"follower_count":\s*(\d+)'))

        return SearchResult(
            platform_id=self.platform_id,
            platform_name=self.platform_name,
            exists=True,
            profile_url=url,
            profile=ProfileFields(
                display_name=display_name or identifier,
                username=identifier,
                avatar_url=avatar,
                bio=bio,
                followers_count=follower_count,
                extra={"link_count": link_count},
            ),
        )
