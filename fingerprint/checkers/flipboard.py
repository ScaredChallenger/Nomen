"""Flipboard checker — HTTP. @handle format. 200 = exists, 404 = not found."""

from __future__ import annotations

import re

from fingerprint.checkers.base import AbstractBaseChecker, _safe_int, _first_match_re
from fingerprint.models import ProfileFields, SearchResult


class FlipboardChecker(AbstractBaseChecker):
    platform_id = "flipboard"
    platform_name = "Flipboard"

    async def check(self, identifier: str) -> SearchResult:
        url = f"https://flipboard.com/@{identifier}"
        resp = await self._client.get_raw(url, timeout=self._timeout)
        text = resp.text
        status = resp.status_code

        if status == 404:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                profile_url=url,
            )

        title_match = re.search(r"<title>([^<]+)</title>", text, re.IGNORECASE)
        display_name = identifier
        if title_match:
            title = title_match.group(1)
            # Format: "Display Name (@handle) on Flipboard"
            match = re.search(r'^(.*?) \(@([^)]+)\) on Flipboard$', title)
            if match:
                display_name = match.group(1).strip()
            elif " on Flipboard" in title:
                display_name = title.replace(" on Flipboard", "").strip()

        avatar = _first_match_re(text, r'property=["\']og:image["\']\s+content=["\']([^"\']+)["\']')

        bio = _first_match_re(text,
            r'<meta\s+name=["\']description["\']\s+content=["\']([^"\']+)["\']'
        )

        follower_count = _safe_int(_first_match_re(text, r'"follower_count":\s*(\d+)'))
        following_count = _safe_int(_first_match_re(text, r'"following_count":\s*(\d+)'))

        return SearchResult(
            platform_id=self.platform_id,
            platform_name=self.platform_name,
            exists=True,
            profile_url=url,
            profile=ProfileFields(
                display_name=display_name,
                username=identifier,
                avatar_url=avatar,
                bio=bio,
                followers_count=follower_count,
                following_count=following_count,
            ),
        )
