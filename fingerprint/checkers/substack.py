"""Substack checker — HTTP. 200 = publication exists, 404 = not found."""

from __future__ import annotations

import re

from fingerprint.checkers.base import AbstractBaseChecker, _first_match_re, _safe_int
from fingerprint.models import ProfileFields, SearchResult


class SubstackChecker(AbstractBaseChecker):
    platform_id = "substack"
    platform_name = "Substack"

    async def check(self, identifier: str) -> SearchResult:
        url = f"https://substack.com/@{identifier}"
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
            suffix = " | Substack"
            if title.endswith(suffix):
                display_name = title[: -len(suffix)].strip()

        avatar = _first_match_re(text, r'property=["\']og:image["\']\s+content=["\']([^"\']+)["\']')

        bio = _first_match_re(text,
            r'<meta\s+name=["\']description["\']\s+content=["\']([^"\']+)["\']'
        )

        subscribers = _safe_int(_first_match_re(text, r'"subscriber_count":\s*(\d+)'))
        posts_count = _safe_int(_first_match_re(text, r'"post_count":\s*(\d+)'))

        website = _first_match_re(text,r'<link\s+rel=["\']canonical["\']\s+href=["\']([^"\']+)["\']')

        return SearchResult(
            platform_id=self.platform_id,
            platform_name=self.platform_name,
            exists=True,
            profile_url=website or url,
            profile=ProfileFields(
                display_name=display_name,
                username=identifier,
                avatar_url=avatar,
                bio=bio,
                website=website,
                extra={"subscriber_count": subscribers, "post_count": posts_count}
                if (subscribers or posts_count) else {},
            ),
        )
