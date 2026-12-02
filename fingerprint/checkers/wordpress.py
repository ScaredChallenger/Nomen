"""WordPress.com checker — HTTP profile/vanity URL detection."""
from __future__ import annotations

from fingerprint.checkers.base import AbstractBaseChecker, _first_match, _safe_int
from fingerprint.models import ProfileFields, SearchResult


class WordPressChecker(AbstractBaseChecker):
    platform_id = "wordpress"
    platform_name = "WordPress.com"

    async def check(self, identifier: str) -> SearchResult:
        # WordPress vanity URLs may not resolve directly; try site directory lookup
        url = f"https://{identifier}.wordpress.com"
        resp = await self._client.get_raw(url, timeout=self._timeout)

        # WordPress redirects vanity URLs or returns 404 for non-existent
        # Check the site directory endpoint as fallback
        if resp.status_code in (404, 301, 302) or (resp.status_code == 200 and "wordpress.com" not in resp.text.lower()):
            alt_url = f"https://wordpress.com/site/{identifier}"
            alt_resp = await self._client.get_raw(alt_url, timeout=self._timeout)
            if alt_resp.status_code == 200:
                resp = alt_resp
                url = alt_url

        if resp.status_code == 404:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                profile_url=url,
            )

        # Real site/profile
        title = _first_match(resp.text, r"<title>([^<]+)</title>")
        display_name = title or identifier
        # Clean title format
        if " — WordPress.com" in str(display_name):
            display_name = display_name.split(" — WordPress.com")[0].strip()
        if " | WordPress.com" in str(display_name):
            display_name = display_name.split(" | WordPress.com")[0].strip()

        avatar = _first_match(resp.text, r'<img[^>]*class="avatar"[^>]*src="([^"]+)"')
        if not avatar:
            avatar = _first_match(resp.text, r'<meta[^>]*property="og:image"[^>]*content="([^"]+)"')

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
