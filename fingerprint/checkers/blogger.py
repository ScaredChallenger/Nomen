"""Blogger checker — HTTP profile detection via blogger.com profile page."""
from __future__ import annotations

from fingerprint.checkers.base import AbstractBaseChecker, _first_match
from fingerprint.models import ProfileFields, SearchResult


class BloggerChecker(AbstractBaseChecker):
    platform_id = "blogger"
    platform_name = "Blogger"

    async def check(self, identifier: str) -> SearchResult:
        url = f"https://www.blogger.com/profile/{identifier}"
        resp = await self._client.get_raw(url, timeout=self._timeout)

        # Blogger may return 400 for missing profiles; treat 400 as a miss
        if resp.status_code == 404 or resp.status_code == 400:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                profile_url=url,
            )

        # Real profile — extract display name and profile image from Blogger HTML
        # Guard against 404 error pages that return 200 with error content
        if "Error" in resp.text and ("Not Found" in resp.text or "404" in resp.text):
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                profile_url=url,
            )

        title = _first_match(resp.text, r"<title>([^<]+)</title>")
        display_name = title or identifier
        if ": Blogger" in str(display_name):
            display_name = display_name.replace(": Blogger", "").strip()

        avatar = _first_match(
            resp.text,
            r'<img[^>]*src="([^"]+)"[^>]*alt="Profile"',
        )
        if not avatar:
            avatar = _first_match(resp.text, r'<img[^>]*class="profile-img"[^>]*src="([^"]+)"')

        bio = _first_match(resp.text, r'<meta[^>]*name="description"[^>]*content="([^"]*)"')

        return SearchResult(
            platform_id=self.platform_id,
            platform_name=self.platform_name,
            exists=True,
            profile_url=url,
            profile=ProfileFields(
                display_name=display_name,
                username=identifier,
                avatar_url=avatar or "",
                bio=bio or "",
            ),
        )
