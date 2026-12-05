"""Discogs checker — API-based user profile detection (web endpoint blocked by Cloudflare)."""
from __future__ import annotations

import httpx

from fingerprint.checkers.base import AbstractBaseChecker, _safe_int
from fingerprint.constants import DEFAULT_TIMEOUT
from fingerprint.models import ProfileFields, SearchResult


class DiscogsChecker(AbstractBaseChecker):
    platform_id = "discogs"
    platform_name = "Discogs"

    async def check(self, identifier: str) -> SearchResult:
        # Web endpoint returns Cloudflare 403 for both real and fake — skip it
        # Use the Discogs API endpoint (public, clean JSON, 200/404 signal)
        api_url = f"https://api.discogs.com/users/{identifier}"
        try:
            async with httpx.AsyncClient(timeout=DEFAULT_TIMEOUT, follow_redirects=True) as client:
                resp = await client.get(api_url, headers={"User-Agent": "Fingerprint-Checker"})
        except Exception:
            resp = None  # Network-level failure — treat as miss

        if resp is None or resp.status_code == 404:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                profile_url=f"https://www.discogs.com/user/{identifier}",
            )

        # Real profile — parse structured JSON from Discogs API
        try:
            data = resp.json()
        except Exception:
            data = {}

        # The Discogs API returns profile info at top level; "profile" field is a string (bio), not a dict.
        profile_data_is_dict = isinstance(data.get("profile"), dict)
        # If "profile" is a string (bio text), use the top-level data directly
        if profile_data_is_dict:
            profile_data = data.get("profile") or data
        else:
            profile_data = data  # Flat data: id, username, name, avatar_url, profile (bio string)

        # Extract fields — handle both dict and flat structures
        if isinstance(profile_data, dict):
            display_name = profile_data.get("name", identifier) or profile_data.get("username", identifier)
            username = profile_data.get("username", identifier) or identifier
            avatar_url = profile_data.get("avatar_url", "")
            avatar = avatar_url if avatar_url else profile_data.get("avatar", "")
            bio = profile_data.get("bio", "")
        else:
            # profile_data is not a dict (shouldn't happen with current fix)
            display_name = identifier
            username = identifier
            avatar = ""
            bio = ""

        # For Discogs, the real profile data (name, username) is at top-level data, not inside a nested profile dict
        # So we also pull directly from the flat response when profile is a bio string
        actual_display_name = data.get("name") or data.get("username", identifier)
        actual_username = data.get("username", identifier)
        actual_avatar = data.get("avatar_url", "")
        actual_bio = data.get("profile", "") if isinstance(data.get("profile"), str) else (profile_data.get("bio", "") if isinstance(profile_data, dict) else "")

        # Use the flat-level data (more reliable) when profile is a bio string
        if isinstance(data.get("profile"), str):
            display_name = actual_display_name
            username = actual_username
            avatar = actual_avatar
            bio = actual_bio

        # Collection/page counts — not part of ProfileFields; skip releases for now
        # (ProfileFields doesn't have releases_count; adding would break model)
        releases = None  # Not extracted — Discogs profile doesn't expose structured release counts in the basic profile response

        return SearchResult(
            platform_id=self.platform_id,
            platform_name=self.platform_name,
            exists=True,
            profile_url=f"https://www.discogs.com/user/{identifier}",
            profile=ProfileFields(
                display_name=display_name,
                username=username,
                avatar_url=avatar,
                bio=bio,
            ),
        )
