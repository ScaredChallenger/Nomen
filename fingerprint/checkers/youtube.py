"""YouTube checker — channel handle HTTP."""

from __future__ import annotations

import re

from fingerprint.checkers.base import AbstractBaseChecker, _safe_int, _first_match
from fingerprint.models import ProfileFields, SearchResult


class YouTubeChecker(AbstractBaseChecker):
    platform_id = "youtube"
    platform_name = "YouTube"

    async def check(self, identifier: str) -> SearchResult:
        url = f"https://youtube.com/@{identifier}"
        resp = await self.get(url)

        text = resp.text

        # Non-existent: "This page isn't available"
        if "This page isn't available" in text or "404 Not Found" in text:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                profile_url=url,
            )

        # Real channel — extract fields
        display_name = _first_match(text, r'<title>([^<]+)</title>')
        if display_name and " - YouTube" in display_name:
            display_name = display_name.replace(" - YouTube", "").strip()
        if not display_name:
            display_name = identifier

        avatar = _first_match(text, r'property="og:image"\s+content="([^"]+)"')
        if not avatar:
            avatar = _first_match(text, r'"avatar":{"url":"([^"]+)"')

        subscriber_count = _safe_int(
            _first_match(text, r'"subscriber_count":\s*"([^"]+)"')
        )
        if not subscriber_count:
            subscriber_count = _safe_int(
                _first_match(text, r'"subscriberCountText":"([^"]+)"')
            )

        video_count = _safe_int(_first_match(text, r'"video_count":\s*(\d+)'))
        view_count = _safe_int(_first_match(text, r'"view_count":\s*"([^"]+)"'))

        country = _first_match(text, r'"country":"([^"]+)"')

        joined_date = _first_match(text, r'"joined_date":"([^"]+)"')

        return SearchResult(
            platform_id=self.platform_id,
            platform_name=self.platform_name,
            exists=True,
            profile_url=url,
            profile=ProfileFields(
                display_name=display_name or identifier,
                username=identifier,
                avatar_url=avatar,
                followers_count=subscriber_count,
                posts_count=video_count,
                extra={"view_count": view_count, "country": country},
                created_at=joined_date,
            ),
        )
