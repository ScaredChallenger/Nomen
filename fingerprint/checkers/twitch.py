"""Twitch checker — content-based detection. Both real and fake return 200."""

from __future__ import annotations

import re

from fingerprint.checkers.base import AbstractBaseChecker, _safe_int
from fingerprint.models import ProfileFields, SearchResult


def _first_match_re(text: str, pattern: str) -> str | None:
    m = re.search(pattern, text)
    return m.group(1) if m else None


class TwitchChecker(AbstractBaseChecker):
    platform_id = "twitch"
    platform_name = "Twitch"

    async def check(self, identifier: str) -> SearchResult:
        url = f"https://twitch.tv/{identifier}"
        resp = await self._client.get_raw(url, timeout=self._timeout)
        text = resp.text
        status = resp.status_code

        # Twitch returns 200 for both real channels and non-existent ones.
        # Detection: look for the "time machine" message which Twitch shows
        # when a channel doesn't exist.
        # Also check for channel-specific JSON data embedded in the page.

        if "You've got the time machine" in text:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                profile_url=url,
            )

        # Check for channel data in the embedded JSON
        # Real channels have: "channel" object with "name", "broadcaster_login"
        has_channel = '"broadcaster_login"' in text or '"channel"' in text
        has_channel_name = _first_match_re(text, r'"broadcaster_login"\s*:\s*"([^"]+)"')

        if not has_channel or not has_channel_name:
            # No channel data found — likely non-existent
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                profile_url=url,
            )

        # Real channel — extract fields from embedded JSON
        title_match = re.search(r"<title>([^<]+)</title>", text, re.IGNORECASE)
        display_name = identifier
        if title_match:
            title = title_match.group(1)
            # Title format: "username - Twitch"
            if " - Twitch" in title:
                display_name = title.replace(" - Twitch", "").strip()

        # Avatar
        avatar = _first_match_re(text, r'property=["\']og:image["\']\s+content=["\']([^"\']+)["\']')
        if not avatar:
            avatar = _first_match_re(text,
                r'["\']thumbnail_url["\']\s*:\s*["\']([^"\']+)["\']'
            )

        # Followers count from embedded data
        followers = _safe_int(
            _first_match_re(text, r'"follower_count"\s*:\s*(\d+)')
        )
        if not followers:
            followers = _safe_int(
                _first_match_re(text, r'"followers":\s*\{[^}]*"total":\s*(\d+)')
            )

        # Currently streaming game
        game_name = _first_match_re(text, r'"game"\s*:\s*\{[^}]*"name"\s*:\s*"([^"]+)"')
        if not game_name:
            game_name = _first_match_re(text, r'"game_name"\s*:\s*"([^"]+)"')

        # Stream status
        is_live = '"is_live":true' in text or '"live":true' in text

        # Viewer count
        viewer_count = _safe_int(
            _first_match_re(text, r'"viewer_count"\s*:\s*(\d+)')
        )

        # Tag list
        tags = _first_match_re(text, r'"tags"\s*:\s*\[([^\]]*)\]')

        return SearchResult(
            platform_id=self.platform_id,
            platform_name=self.platform_name,
            exists=True,
            profile_url=url,
            profile=ProfileFields(
                display_name=display_name,
                username=identifier,
                avatar_url=avatar,
                followers_count=followers,
                extra={
                    "game_name": game_name,
                    "is_live": is_live,
                    "viewer_count": viewer_count,
                    "tags": tags,
                },
            ),
        )
