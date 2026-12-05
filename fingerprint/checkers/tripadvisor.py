"""TripAdvisor checker — HTTP. /Profile/{identifier} format. 200 = exists, 404 = not found."""

from __future__ import annotations

import re

from fingerprint.checkers.base import AbstractBaseChecker, _first_match_re, _safe_int
from fingerprint.models import ProfileFields, SearchResult


class TripAdvisorChecker(AbstractBaseChecker):
    platform_id = "tripadvisor"
    platform_name = "TripAdvisor"

    async def check(self, identifier: str) -> SearchResult:
        url = f"https://www.tripadvisor.com/Profile/{identifier}"
        resp = await self._client.get_raw(url, timeout=self._timeout)
        text = resp.text
        status = resp.status_code

        if status == 404:
            title_match = re.search(r"<title>([^<]+)</title>", text, re.IGNORECASE)
            if title_match and ("404" in title_match.group(1) or "Not Found" in title_match.group(1)):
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
            if " | TripAdvisor" in title:
                display_name = title.split(" | ")[0].strip()
            elif "TripAdvisor" not in title:
                display_name = title.strip()

        avatar = _first_match_re(text, r'property=["\']og:image["\']\s+content=["\']([^"\']+)["\']')

        og_title = _first_match_re(text, r'property=["\']og:title["\']\s+content=["\']([^"\']+)["\']')
        if og_title and og_title != "TripAdvisor":
            display_name = og_title

        bio = _first_match_re(text,
            r'<meta\s+name=["\']description["\']\s+content=["\']([^"\']+)["\']'
        )

        canonical = _first_match_re(text,
            r'<link\s+rel=["\']canonical["\']\s+href=["\']([^"\']+)["\']'
        )

        location = _first_match_re(text,r'"location"\s*:\s*"([^"]+)"')

        review_count = _safe_int(_first_match_re(text, r'"reviewCount"\s*:\s*(\d+)'))
        if not review_count:
            review_count = _safe_int(_first_match_re(text, r'href="[^"]*reviews[^"]*"[^>]*>([\d,]+)<'))
        helpful_votes = _safe_int(_first_match_re(text, r'"helpfulVotes"\s*:\s*(\d+)'))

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
                location=location,
                extra={
                    "review_count": review_count,
                    "helpful_votes": helpful_votes,
                } if (review_count or helpful_votes) else {},
            ),
        )
