"""Tumblr checker — HTTP. @handle format. 200 = exists, 404 = not found."""

from __future__ import annotations

import re

from fingerprint.checkers.base import AbstractBaseChecker, _safe_int, _first_match_re
from fingerprint.models import ProfileFields, SearchResult


class TumblrChecker(AbstractBaseChecker):
    platform_id = "tumblr"
    platform_name = "Tumblr"

    async def check(self, identifier: str) -> SearchResult:
        url = f"https://tumblr.com/@{identifier}"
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
            suffix = " on Tumblr"
            if title.endswith(suffix):
                candidate = title[: -len(suffix)].strip()
                if candidate.startswith("@"):
                    candidate = candidate[1:]
                display_name = candidate or identifier

        avatar = _first_match_re(text, r'property=["\']og:image["\']\s+content=["\']([^"\']+)["\']')

        bio = _first_match_re(text,
            r'<meta\s+name=["\']description["\']\s+content=["\']([^"\']+)["\']'
        )

        blog_url = _first_match_re(text,
            r'<link\s+rel=["\']canonical["\']\s+href=["\']([^"\']+)["\']'
        )

        post_count = _safe_int(_first_match_re(text, r'"post_count":\s*(\d+)'))
        followers = _safe_int(_first_match_re(text, r'"follower_count":\s*(\d+)'))

        blog_title = _first_match_re(text,r'"blog_title"\s*:\s*"([^"]+)"')
        if not blog_title:
            blog_title = _first_match_re(text,r'"title"\s*:\s*"([^"]+)"')

        is_custom = '"custom_domain"' in text or '"custom_url"' in text

        return SearchResult(
            platform_id=self.platform_id,
            platform_name=self.platform_name,
            exists=True,
            profile_url=blog_url or url,
            profile=ProfileFields(
                display_name=display_name,
                username=identifier,
                avatar_url=avatar,
                bio=bio,
                extra={
                    "blog_title": blog_title,
                    "is_custom": is_custom,
                    "post_count": post_count,
                    "followers": followers,
                } if (blog_title or post_count or followers) else {},
            ),
        )
