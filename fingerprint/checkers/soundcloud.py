"""SoundCloud checker — HTTP."""

from __future__ import annotations

import re

from fingerprint.checkers.base import AbstractBaseChecker, _safe_int, _first_match
from fingerprint.models import ProfileFields, SearchResult


class SoundCloudChecker(AbstractBaseChecker):
    platform_id = "soundcloud"
    platform_name = "SoundCloud"

    async def check(self, identifier: str) -> SearchResult:
        url = f"https://soundcloud.com/{identifier}"
        resp = await self.get(url)

        text = resp.text

        # Non-existent: 404 page
        if "404 - So" in text or "Page not found" in text:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                profile_url=url,
            )

        # Real profile — extract fields
        display_name = _first_match(text, r'<title>([^<]+)</title>')
        if display_name and " | SoundCloud" in display_name:
            display_name = display_name.replace(" | SoundCloud", "").strip()
        if not display_name:
            display_name = identifier

        avatar = _first_match(text, r'property="og:image"\s+content="([^"]+)"')
        if not avatar:
            avatar = _first_match(text, r'data-src="([^"]+)"')

        description = _first_match(text, r'<meta\s+name="description"\s+content="([^"]+)"')

        follower_count = _safe_int(_first_match(text, r'"followers_count":\s*(\d+)'))
        following_count = _safe_int(_first_match(text, r'"following_count":\s*(\d+)'))
        track_count = _safe_int(_first_match(text, r'"track_count":\s*(\d+)'))
        playlist_count = _safe_int(_first_match(text, r'"playlist_count":\s*(\d+)'))

        return SearchResult(
            platform_id=self.platform_id,
            platform_name=self.platform_name,
            exists=True,
            profile_url=url,
            profile=ProfileFields(
                display_name=display_name or identifier,
                username=identifier,
                avatar_url=avatar,
                description=description,
                followers_count=follower_count,
                following_count=following_count,
                posts_count=track_count,
                extra={"playlist_count": playlist_count},
            ),
        )
