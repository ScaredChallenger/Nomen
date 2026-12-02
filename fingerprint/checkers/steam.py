"""Steam checker — vanity URL HTTP. Fixed."""

from __future__ import annotations

import re

from fingerprint.checkers.base import AbstractBaseChecker, _first_match, _safe_int
from fingerprint.models import ProfileFields, SearchResult


class SteamChecker(AbstractBaseChecker):
    platform_id = "steam"
    platform_name = "Steam"

    async def check(self, identifier: str) -> SearchResult:
        url = f"https://steamcommunity.com/id/{identifier}"
        resp = await self._client.get_raw(url, timeout=self._timeout)
        text = resp.text
        status = resp.status_code

        # Steam returns different pages for:
        # - Real profile: 200, title="Steam Community :: DisplayName"
        # - Non-existent vanity: 404 with "Error" in title or content
        # - Login wall (if not signed in): redirect to login page

        # Check for 404 / error page first
        if "Error" in text and ("404" in text or "Community :: Error" in text):
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                profile_url=url,
            )

        if status == 404:
            # Double-check: if it's a 404 with profile-like content, it might
            # be a login redirect. But 404 + "Error" in title is a clear miss.
            title_match = re.search(r"<title>([^<]+)</title>", text, re.IGNORECASE)
            if title_match and "Error" in title_match.group(1):
                return SearchResult(
                    platform_id=self.platform_id,
                    platform_name=self.platform_name,
                    exists=False,
                    profile_url=url,
                )

        # Login wall detection — Steam redirects to login if not signed in
        # Look for login form indicators
        if "action=\"/login\"" in text or 'name="username"' in text:
            # We hit a login wall — can't determine if profile exists without auth
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                error="Login wall — authentication required to verify",
                profile_url=url,
            )

        # Real profile — extract fields from the page
        # Title: "Steam Community :: DisplayName"
        title_match = re.search(r"<title>([^<]+)</title>", text, re.IGNORECASE)
        display_name = identifier
        if title_match:
            title = title_match.group(1)
            prefix = "Steam Community :: "
            if title.startswith(prefix):
                display_name = title[len(prefix):].strip()
            elif title != "Steam Community :: Error":
                display_name = title.strip()

        # Avatar URLs — Steam stores these in the page source as var declarations
        # or in JSON-like structures
        avatar_full = _first_match(
            text, r'avatarfull["\']?\s*:\s*["\']?([^"\'<>]+)'
        )
        if not avatar_full:
            avatar_full = _first_match(text, r'prop_id="avatarFull"[^>]*>\s*([^<]+)')
        if not avatar_full:
            # Try the JSON-LD or script data approach
            avatar_full = _first_match(text, r'"avatarfull"\s*:\s*"([^"]+)"')

        avatar_medium = _first_match(text, r'"avatarmedium"\s*:\s*"([^"]+)"')
        avatar_small = _first_match(text, r'"avatarsmall"\s*:\s*"([^"]+)"')

        # Real name (privacy-dependent, may be empty)
        real_name = _first_match(text, r'"realname"\s*:\s*"([^"]+)"')

        # Location
        location = _first_match(text, r'"location"\s*:\s*"([^"]+)"')

        # Summary / profile text
        summary = _first_match(text, r'"summary"\s*:\s*"([^"]+)"')

        # Profile URL (the actual vanity URL)
        profile_url_match = re.search(r'profileurl["\']?\s*:\s*["\']([^"\']+)["\']', text)
        resolved_url = profile_url_match.group(1) if profile_url_match else url

        # Members since
        members_since = _first_match(text, r'"membersince"\s*:\s*"([^"]+)"')

        # Last logoff
        last_login = _first_match(text, r'"lastlogoff"\s*:\s*"([^"]+)"')

        # Playtime (in minutes)
        playtime = _safe_int(_first_match(text, r'"timecreated"\s*:\s*(\d+)'))

        # Determine best avatar URL
        avatar_url = None
        for candidate in [avatar_full, avatar_medium, avatar_small]:
            if candidate and candidate != identifier:
                avatar_url = candidate
                break

        return SearchResult(
            platform_id=self.platform_id,
            platform_name=self.platform_name,
            exists=True,
            profile_url=resolved_url,
            profile=ProfileFields(
                display_name=display_name,
                username=identifier,
                avatar_url=avatar_url,
                extra={
                    "real_name": real_name,
                    "location": location,
                    "summary": summary,
                    "members_since": members_since,
                    "last_login": last_login,
                    "playtime_minutes": playtime,
                },
                created_at=members_since,
            ),
        )
