"""itch.io checker — HTTP profile detection for indie game marketplace."""
from __future__ import annotations

from fingerprint.checkers.base import AbstractBaseChecker, _first_match
from fingerprint.models import ProfileFields, SearchResult


class ItchIOChecker(AbstractBaseChecker):
    platform_id = "itchio"
    platform_name = "itch.io"

    async def check(self, identifier: str) -> SearchResult:
        url = f"https://itch.io/{identifier}"
        resp = await self._client.get_raw(url, timeout=self._timeout)

        if resp.status_code == 404:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                profile_url=url,
            )

        # Real profile — extract fields from HTML title / meta tags
        title = _first_match(resp.text, r"<title>([^<]+)</title>")
        display_name = title or identifier

        avatar = _first_match(
            resp.text,
            r'<meta[^>]*property="og:image"[^>]*content="([^"]+)"'
        )
        if not avatar:
            avatar = _first_match(
                resp.text,
                r'<meta[^>]*name="twitter:image"[^>]*content="([^"]+)"'
            )

        bio = _first_match(resp.text, r'<meta[^>]*name="description"[^>]*content="([^"]*)"')

        return SearchResult(
            platform_id=self.platform_id,
            platform_name=self.platform_name,
            exists=True,
            profile_url=url,
            profile=ProfileFields(
                display_name=display_name,
                username=identifier,
                avatar_url=avatar,
                bio=bio or "",
            ),
        )
