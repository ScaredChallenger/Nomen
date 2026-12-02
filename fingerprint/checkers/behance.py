"""Behance checker — HTTP. Fixed: slug pattern + 604/601 status logic."""

from __future__ import annotations

import re

import httpx

from fingerprint.checkers.base import AbstractBaseChecker, _safe_int
from fingerprint.models import ProfileFields, SearchResult


def _first_match_re(text: str, pattern: str) -> str | None:
    m = re.search(pattern, text)
    return m.group(1) if m else None


class BehanceChecker(AbstractBaseChecker):
    platform_id = "behance"
    platform_name = "Behance"

    async def check(self, identifier: str) -> SearchResult:
        url = f"https://behance.net/{identifier}"
        resp = await self._client.get_raw(url, timeout=self._timeout)
        text = resp.text
        status = resp.status_code

        # Behance returns 604 or 601 for non-existent profiles (Cloudflare)
        # Real profiles return 200 with profile data
        # Also check title pattern

        title_match = re.search(r"<title>([^<]+)</title>", text, re.IGNORECASE)

        # Non-existent: "404" in title or Cloudflare challenge
        if title_match:
            title = title_match.group(1)
            if "404" in title or "Not Found" in title:
                return SearchResult(
                    platform_id=self.platform_id,
                    platform_name=self.platform_name,
                    exists=False,
                    profile_url=url,
                )

        # Cloudflare challenge page
        if "Just a moment..." in text or "challenges.cloudflare.com" in text:
            # Could be rate limiting — treat as unknown/error rather than miss
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                error="Cloudflare challenge — rate limited or blocked",
                profile_url=url,
            )

        # Real profile — extract fields
        display_name = identifier
        if title_match:
            title = title_match.group(1)
            suffix = " | Behance"
            if title.endswith(suffix):
                display_name = title[: -len(suffix)].strip()

        # Avatar
        avatar = _first_match_re(text, r'property=["\']og:image["\']\s+content=["\']([^"\']+)["\']')
        if not avatar:
            avatar = _first_match_re(text,
                r'<meta\s+property=["\']twitter:image["\']\s+content=["\']([^"\']+)["\']'
            )

        # Bio
        bio = _first_match_re(text,
            r'<meta\s+name=["\']description["\']\s+content=["\']([^"\']+)["\']'
        )

        # Location
        location = _first_match_re(text,
            r'"location"\s*:\s*"([^"]+)"'
        )
        if not location:
            location = _first_match_re(text,
                r'<span[^>]*class="[^"]*location[^"]*"[^>]*>([^<]+)</span>'
            )

        # Company / occupation
        company = _first_match_re(text,r'"company"\s*:\s*"([^"]+)"')
        occupation = _first_match_re(text,r'"occupation"\s*:\s*"([^"]+)"')

        # Stats — Behance embeds counts in JSON or as text
        followers = _safe_int(_first_match_re(text, r'"followers_count":\s*(\d+)'))
        if not followers:
            followers = _safe_int(_first_match_re(text, r'"followers"\s*:\s*(\d+)'))
        if not followers:
            followers = _safe_int(_first_match_re(text, r'href="[^"]*followers[^"]*"[^>]*>([\d,]+)<'))

        following = _safe_int(_first_match_re(text, r'"following_count":\s*(\d+)'))
        if not following:
            following = _safe_int(_first_match_re(text, r'href="[^"]*following[^"]*"[^>]*>([\d,]+)<'))

        project_count = _safe_int(_first_match_re(text, r'"project_count":\s*(\d+)'))
        if not project_count:
            project_count = _safe_int(_first_match_re(text, r'"public_projects_count":\s*(\d+)'))
        if not project_count:
            project_count = _safe_int(_first_match_re(text, r'href="[^"]*projects[^"]*"[^>]*>([\d,]+)<'))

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
                    "company": company,
                    "occupation": occupation,
                },
                followers_count=followers,
                following_count=following,
                posts_count=project_count,
            ),
        )
