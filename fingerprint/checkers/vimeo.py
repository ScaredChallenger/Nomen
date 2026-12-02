"""Vimeo checker — HTTP. Fixed: uses content signals, not just status."""

from __future__ import annotations

import re

from fingerprint.checkers.base import AbstractBaseChecker, _first_match, _safe_int
from fingerprint.models import ProfileFields, SearchResult


class VimeoChecker(AbstractBaseChecker):
    platform_id = "vimeo"
    platform_name = "Vimeo"

    async def check(self, identifier: str) -> SearchResult:
        url = f"https://vimeo.com/{identifier}"
        resp = await self._client.get_raw(url, timeout=self._timeout)
        text = resp.text
        status = resp.status_code

        # Vimeo returns different pages depending on the identifier:
        # - Real vanity/profile: 200, title=UserName, has og:image with portrait
        # - Fake/invalid: 404, title="Vimeo" (generic), no user og:image
        # - Some pages return 200 but are generic (e.g. /videos/...)
        # Detection relies on og:title and og:image content

        # Check for 404 first — clear miss
        if status == 404:
            # If title is "Vimeo" (generic), definitely a miss
            title_match = re.search(r'<title[^>]*>([^<]+)</title>', text, re.IGNORECASE)
            if title_match and title_match.group(1).strip() == "Vimeo":
                return SearchResult(
                    platform_id=self.platform_id,
                    platform_name=self.platform_name,
                    exists=False,
                    profile_url=url,
                )
            # 404 but title is something else — could be a deleted profile
            # Treat as miss for now
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                profile_url=url,
            )

        # Status 200 — could be real profile or generic page
        # Check for profile-specific signals
        has_og_profile_type = (
            'og:type" content="profile"' in text
            or "og:type\" content=\"profile\"" in text
        )
        
        # Check for user portrait image (real profiles have this)
        og_image_match = re.search(
            r'og:image"\s+content="([^"]+)"', text
        )
        has_portrait = og_image_match and "portrait" in og_image_match.group(1)
        
        # Check og:title — should be user name, not "Vimeo"
        og_title_match = re.search(
            r'og:title"\s+content="([^"]+)"', text
        )
        og_title = og_title_match.group(1) if og_title_match else ""
        
        title_match = re.search(r'<title[^>]*>([^<]+)</title>', text, re.IGNORECASE)
        page_title = title_match.group(1).strip() if title_match else ""

        # Real profile signals:
        # - og:type=profile
        # - og:image with portrait
        # - og:title different from "Vimeo"
        # - page title different from "Vimeo"
        # - RSS feed link present (vanity URLs have this)
        rss_link = 'videos/rss"' in text or "videos/rss\"" in text
        
        is_profile = (
            (has_og_profile_type or has_portrait or rss_link)
            and page_title != "Vimeo"
            and og_title and og_title != "Vimeo"
        )

        if not is_profile:
            # 200 but not a user profile — could be videos page, about page, etc.
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                profile_url=url,
            )

        # Real profile — extract fields
        display_name = og_title if og_title else page_title
        if display_name == "Vimeo":
            display_name = identifier

        avatar_url = None
        if og_image_match:
            avatar_url = og_image_match.group(1)

        bio = _first_match(
            text, r'<meta[^>]*name="description"[^>]*content="([^"]+)"'
        )
        
        # Canonical URL
        canonical = _first_match(
            text, r'<link[^>]*rel="canonical"[^>]*href="([^"]+)"'
        )
        profile_url = canonical or url

        # Try to extract user ID from al:ios:url or similar
        user_id_match = re.search(r'users/(\d+)', text)
        user_id = user_id_match.group(1) if user_id_match else None

        # Bio from meta description
        if not bio:
            bio = _first_match(
                text, r'<meta[^>]*name="description"[^>]*content="([^"]+)"'
            )

        return SearchResult(
            platform_id=self.platform_id,
            platform_name=self.platform_name,
            exists=True,
            profile_url=profile_url,
            profile=ProfileFields(
                display_name=display_name,
                username=identifier,
                avatar_url=avatar_url,
                bio=bio,
                extra={
                    "user_id": user_id,
                } if user_id else {},
            ),
        )
