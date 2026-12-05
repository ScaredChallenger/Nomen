"""ArtStation checker — HTTP. 200 = exists, 404 = not found."""

from __future__ import annotations

import re

from fingerprint.checkers.base import AbstractBaseChecker, _first_match_re, _safe_int
from fingerprint.models import ProfileFields, SearchResult


class ArtStationChecker(AbstractBaseChecker):
    platform_id = "artstation"
    platform_name = "ArtStation"

    async def check(self, identifier: str) -> SearchResult:
        url = f"https://artstation.com/{identifier}"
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
            suffix = " | ArtStation"
            if title.endswith(suffix):
                display_name = title[: -len(suffix)].strip()

        avatar = _first_match_re(text, r'property=["\']og:image["\']\s+content=["\']([^"\']+)["\']')

        bio = _first_match_re(text,
            r'<meta\s+name=["\']description["\']\s+content=["\']([^"\']+)["\']'
        )

        location = _first_match_re(text,r'"location"\s*:\s*"([^"]+)"')
        website = _first_match_re(text,r'"website"\s*:\s*"([^"]+)"')

        followers = _safe_int(_first_match_re(text, r'"followers_count":\s*(\d+)'))
        following = _safe_int(_first_match_re(text, r'"following_count":\s*(\d+)'))
        projects = _safe_int(_first_match_re(text, r'"project_count":\s*(\d+)'))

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
                location=location,
                website=website,
                followers_count=followers,
                following_count=following,
                posts_count=projects,
            ),
        )
