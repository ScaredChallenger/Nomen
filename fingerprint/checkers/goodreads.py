"""Goodreads checker — HTTP. 200 = exists, 404 = not found."""

from __future__ import annotations

import re

from fingerprint.checkers.base import AbstractBaseChecker, _first_match_re, _safe_int
from fingerprint.models import ProfileFields, SearchResult


class GoodreadsChecker(AbstractBaseChecker):
    platform_id = "goodreads"
    platform_name = "Goodreads"

    async def check(self, identifier: str) -> SearchResult:
        url = f"https://www.goodreads.com/user/show/{identifier}"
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
            # Title format: "Username (N books) | Goodreads"
            if " | Goodreads" in title:
                name_part = title.split(" | ")[0].strip()
                name_part = re.sub(r'\s*\(\d+\s+books?\)', '', name_part).strip()
                display_name = name_part or identifier

        avatar = _first_match_re(text, r'property=["\']og:image["\']\s+content=["\']([^"\']+)["\']')
        og_title = _first_match_re(text, r'property=["\']og:title["\']\s+content=["\']([^"\']+)["\']')
        if og_title:
            display_name = og_title

        bio = _first_match_re(text,
            r'<meta\s+name=["\']description["\']\s+content=["\']([^"\']+)["\']'
        )

        books_read = _safe_int(_first_match_re(text, r'"books_read"\s*:\s*(\d+)'))
        if not books_read:
            books_read = _safe_int(_first_match_re(text, r'(\d+)\s+books?\s+currently reading'))
        reviews = _safe_int(_first_match_re(text, r'"review_count"\s*:\s*(\d+)'))
        if not reviews:
            reviews = _safe_int(_first_match_re(text, r'(\d+)\s+reviews'))
        followers = _safe_int(_first_match_re(text, r'"followers"\s*:\s*(\d+)'))
        if not followers:
            followers = _safe_int(_first_match_re(text, r'href="[^"]*followers[^"]*"[^>]*>([\d,]+)<'))
        following = _safe_int(_first_match_re(text, r'"following"\s*:\s*(\d+)'))

        location = _first_match_re(text,r'"location"\s*:\s*"([^"]+)"')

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
                extra={
                    "books_read": books_read,
                    "review_count": reviews,
                    "followers": followers,
                    "following": following,
                } if (books_read or reviews or followers or following) else {},
            ),
        )
