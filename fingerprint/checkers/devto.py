"""Dev.to checker — HTTP. Confirmed pattern: 200 = exists, 404 title = miss."""

from __future__ import annotations

import re

from fingerprint.checkers.base import AbstractBaseChecker, _safe_int
from fingerprint.models import ProfileFields, SearchResult


def _first_match_re(text: str, pattern: str) -> str | None:
    m = re.search(pattern, text)
    return m.group(1) if m else None


class DevToChecker(AbstractBaseChecker):
    platform_id = "devto"
    platform_name = "Dev.to"

    async def check(self, identifier: str) -> SearchResult:
        url = f"https://dev.to/{identifier}"
        resp = await self._client.get_raw(url, timeout=self._timeout)
        text = resp.text
        status = resp.status_code

        # 404 page: title "404: Page Not Found"
        if status == 404 or "404: Page Not Found" in text:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                profile_url=url,
            )

        # Real profile: extract from HTML
        title_match = re.search(r"<title>([^<]+)</title>", text, re.IGNORECASE)
        display_name = identifier
        if title_match:
            title = title_match.group(1)
            suffix = " - DEV Community"
            if title.endswith(suffix):
                display_name = title[: -len(suffix)].strip()

        avatar = _first_match_re(text, r'property=["\']og:image["\']\s+content=["\']([^"\']+)["\']')
        if not avatar:
            avatar = _first_match_re(text, r'<img[^>]+data-original-src=["\']([^"\']+)["\']')

        bio = _first_match_re(text,
            r'<meta\s+name=["\']description["\']\s+content=["\']([^"\']+)["\']'
        )

        # Stats from embedded JSON or page
        followers = _safe_int(_first_match_re(text, r'"follower_count":\s*(\d+)'))
        following = _safe_int(_first_match_re(text, r'"following_count":\s*(\d+)'))

        created = _first_match_re(text, r'"created_at":"([^"]+)"')

        # Public repos / articles count
        article_count = _safe_int(_first_match_re(text, r'"article_count":\s*(\d+)'))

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
                followers_count=followers,
                following_count=following,
                posts_count=article_count,
                created_at=created,
            ),
        )
