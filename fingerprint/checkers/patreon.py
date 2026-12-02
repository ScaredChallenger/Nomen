"""Patreon checker — HTTP. /{identifier} format. 200 = exists, 404 = not found."""

from __future__ import annotations

import re

from fingerprint.checkers.base import AbstractBaseChecker, _safe_int, _first_match_re
from fingerprint.models import ProfileFields, SearchResult


class PatreonChecker(AbstractBaseChecker):
    platform_id = "patreon"
    platform_name = "Patreon"

    async def check(self, identifier: str) -> SearchResult:
        url = f"https://patreon.com/{identifier}"
        resp = await self._client.get_raw(url, timeout=self._timeout)
        text = resp.text
        status = resp.status_code

        if status == 404:
            title_match = re.search(r"<title>([^<]+)</title>", text, re.IGNORECASE)
            if title_match and "Not found" in title_match.group(1):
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
            if " | Patreon" in title:
                display_name = title.split(" | ")[0].strip()
            elif "Patreon" not in title and title != "Patreon":
                display_name = title.strip()

        avatar = _first_match_re(text, r'property=["\']og:image["\']\s+content=["\']([^"\']+)["\']')
        if not avatar:
            avatar = _first_match_re(text,
                r'<meta\s+name=["\']twitter:image["\']\s+content=["\']([^"\']+)["\']'
            )

        og_title = _first_match_re(text,
            r'property=["\']og:title["\']\s+content=["\']([^"\']+)["\']'
        )
        if og_title and og_title != "Patreon":
            display_name = og_title.split(" | ")[0].strip() if " | " in og_title else og_title

        bio = _first_match_re(text,
            r'<meta\s+name=["\']description["\']\s+content=["\']([^"\']+)["\']'
        )

        canonical = _first_match_re(text,
            r'<link\s+rel=["\']canonical["\']\s+href=["\']([^"\']+)["\']'
        )

        follower_count = _safe_int(_first_match_re(text, r'"followerCount":\s*(\d+)'))
        if not follower_count:
            follower_count = _safe_int(_first_match_re(text, r'"followers":\s*(\d+)'))

        pledge_count = _safe_int(_first_match_re(text, r'"pledgeCount":\s*(\d+)'))
        has_tiers = '"tiers"' in text or '"tier"' in text

        return SearchResult(
            platform_id=self.platform_id,
            platform_name=self.platform_name,
            exists=True,
            profile_url=canonical or url,
            profile=ProfileFields(
                display_name=display_name,
                username=identifier,
                avatar_url=avatar,
                bio=bio,
                extra={
                    "follower_count": follower_count,
                    "pledge_count": pledge_count,
                    "has_tiers": has_tiers,
                } if (follower_count or pledge_count or has_tiers) else {},
            ),
        )
