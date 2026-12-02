"""Bandcamp checker — HTTP profile detection via bandcamp subdomain URL pattern."""
from __future__ import annotations

from fingerprint.checkers.base import AbstractBaseChecker, _first_match, _safe_int
from fingerprint.models import ProfileFields, SearchResult


class BandcampChecker(AbstractBaseChecker):
    platform_id = "bandcamp"
    platform_name = "Bandcamp"

    async def check(self, identifier: str) -> SearchResult:
        url = f"https://{identifier}.bandcamp.com"
        resp = await self._client.get_raw(url, timeout=self._timeout)

        if resp.status_code == 404:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                profile_url=url,
            )

        # Real profile — detect via title pattern (Bandcamp collection pages use "Name's collection | Bandcamp")
        title = _first_match(resp.text, r"<title>([^<]+)</title>")
        # Filter out generic/homepage titles that don't contain the user identifier
        if not title or "bandcamp" not in title.lower():
            # Could be a redirect or generic landing page — treat cautiously
            pass  # Continue to parse other fields

        display_name = identifier
        if title:
            # Bandcamp title format: "Artist Name's collection | Bandcamp"
            if "'s collection | Bandcamp" in title:
                display_name = title.split("'s collection | Bandcamp")[0].strip()
            elif " | Bandcamp" in title:
                display_name = title.split(" | Bandcamp")[0].strip()

        avatar = _first_match(
            resp.text,
            r'<meta[^>]*property="og:image"[^>]*content="([^"]+)"'
        )
        if not avatar:
            avatar = _first_match(resp.text, r'<meta[^>]*name="twitter:image"[^>]*content="([^"]+)"')

        bio = _first_match(resp.text, r'<meta[^>]*name="description"[^>]*content="([^"]*)"')

        # Try to extract a release/track count from HTML (approximate — Bandcamp doesn't expose structured counts)
        release_text = _first_match(resp.text, r'"release":\s*\d+')
        # No structured count available for Bandcamp profiles; leave as None

        return SearchResult(
            platform_id=self.platform_id,
            platform_name=self.platform_name,
            exists=True,
            profile_url=url,
            profile=ProfileFields(
                display_name=display_name,
                username=identifier,
                avatar_url=avatar or "",
                bio=bio or "Profile on Bandcamp",
            ),
        )
