"""Strava checker — HTTP profile detection requiring numeric athlete ID."""
from __future__ import annotations

from fingerprint.checkers.base import AbstractBaseChecker, _first_match, _safe_int
from fingerprint.models import ProfileFields, SearchResult


class StravaChecker(AbstractBaseChecker):
    platform_id = "strava"
    platform_name = "Strava"

    async def check(self, identifier: str) -> SearchResult:
        # Strava uses numeric athlete IDs for profile URLs, not usernames.
        # The identifier passed is expected to be a numeric athlete ID.
        # Try to resolve from vanity/name if user passes a non-numeric identifier
        # by probing the athlete endpoint with the identifier directly.
        url = f"https://www.strava.com/athletes/{identifier}"
        resp = await self._client.get_raw(url, timeout=self._timeout)

        if resp.status_code == 404:
            # Could be a numeric ID that doesn't exist, or a non-numeric identifier that needs resolution
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                profile_url=url,
                error="Numeric athlete ID not found — Strava requires numeric IDs (not usernames)",
            )

        # Real athlete profile
        title = _first_match(resp.text, r"<title>([^<]+)</title>")
        display_name = identifier  # Numeric IDs don't have usernames; display is typically the athlete's name
        if title and "Strava" not in str(title):
            # Try to extract athlete name from title (Strava title format varies)
            display_name = str(title).strip()

        avatar = _first_match(resp.text, r'<img[^>]*src="([^"]+)"[^>]*alt="[^"]*avatar[^"]*"')
        if not avatar:
            avatar = _first_match(resp.text, r'<img[^>]*class="avatar"[^>]*src="([^"]+)"')

        bio = _first_match(resp.text, r'<meta[^>]*name="description"[^>]*content="([^"]*)"')

        # Try to extract athlete stats from structured data or visible HTML
        stats_text = _first_match(resp.text, r'"stats"\s*:\s*\{[^}]*"all_followers"\s*:\s*(\d+)')
        # Approximate: extract follower/following/post signals from visible HTML text
        followers_text = _first_match(resp.text, r'([\d,]+)\s*followers')
        followers = _safe_int(followers_text) if followers_text else None

        posts_text = _first_match(resp.text, r'([\d,]+)\s*activities')
        posts = _safe_int(posts_text) if posts_text else None

        return SearchResult(
            platform_id=self.platform_id,
            platform_name=self.platform_name,
            exists=True,
            profile_url=url,
            profile=ProfileFields(
                display_name=display_name,
                username=str(identifier),
                avatar_url=avatar or "",
                bio=bio or "",
                followers_count=followers,
                posts_count=posts,
            ),
        )
