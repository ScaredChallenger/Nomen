"""Hashnode checker — HTTP. 200 = exists, 404 = not found."""

from __future__ import annotations

import re

from fingerprint.checkers.base import AbstractBaseChecker, _safe_int, _first_match_re
from fingerprint.models import ProfileFields, SearchResult


class HashnodeChecker(AbstractBaseChecker):
    platform_id = "hashnode"
    platform_name = "Hashnode"

    async def check(self, identifier: str) -> SearchResult:
        url = f"https://hashnode.com/{identifier}"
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
            suffix = " | Hashnode"
            if title.endswith(suffix):
                display_name = title[: -len(suffix)].strip()

        avatar = _first_match_re(text, r'property=["\']og:image["\']\s+content=["\']([^"\']+)["\']')

        bio = _first_match_re(text,
            r'<meta\s+name=["\']description["\']\s+content=["\']([^"\']+)["\']'
        )

        followers = _safe_int(_first_match_re(text, r'"follower_count":\s*(\d+)'))
        posts = _safe_int(_first_match_re(text, r'"post_count":\s*(\d+)'))

        website = _first_match_re(text,r'"website"\s*:\s*"([^"]+)"')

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
                website=website,
                followers_count=followers,
                posts_count=posts,
            ),
        )
