"""Last.fm checker — HTTP. 200 = exists, 404 = not found."""

from __future__ import annotations

import re

from fingerprint.checkers.base import AbstractBaseChecker, _first_match_re, _safe_int
from fingerprint.models import ProfileFields, SearchResult


class LastFMChecker(AbstractBaseChecker):
    platform_id = "lastfm"
    platform_name = "Last.fm"

    async def check(self, identifier: str) -> SearchResult:
        url = f"https://last.fm/user/{identifier}"
        resp = await self._client.get_raw(url, timeout=self._timeout)
        text = resp.text
        status = resp.status_code

        if status == 404:
            title_match = re.search(r"<title>([^<]+)</title>", text, re.IGNORECASE)
            if title_match and "Not Found" in title_match.group(1):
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
            if "Music Profile" in title and "Last.fm" in title:
                name_part = title.split("Music Profile")[0].strip()
                if name_part.endswith("'s"):
                    name_part = name_part[:-2].strip()
                display_name = name_part or identifier

        avatar = _first_match_re(text, r'property=["\']og:image["\']\s+content=["\']([^"\']+)["\']')

        bio = _first_match_re(text,
            r'<meta\s+name=["\']description["\']\s+content=["\']([^"\']+)["\']'
        )

        play_count = _safe_int(_first_match_re(text, r'"play_count":\s*(\d+)'))
        if not play_count:
            play_count = _safe_int(_first_match_re(text, r'(\d+)\s+plays?'))
        artist_count = _safe_int(_first_match_re(text, r'"artist_count":\s*(\d+)'))
        friend_count = _safe_int(_first_match_re(text, r'"friend_count":\s*(\d+)'))
        tag_count = _safe_int(_first_match_re(text, r'"tag_count":\s*(\d+)'))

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
                extra={
                    "play_count": play_count,
                    "artist_count": artist_count,
                    "friend_count": friend_count,
                    "tag_count": tag_count,
                } if (play_count or artist_count or friend_count) else {},
            ),
        )
