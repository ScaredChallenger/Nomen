"""Medium checker — fixed detection. Handles Cloudflare challenges gracefully."""

from __future__ import annotations

import re

from fingerprint.checkers.base import AbstractBaseChecker, _first_match_re, _safe_int
from fingerprint.models import ProfileFields, SearchResult


class MediumChecker(AbstractBaseChecker):
    platform_id = "medium"
    platform_name = "Medium"

    async def check(self, identifier: str) -> SearchResult:
        url = f"https://medium.com/@{identifier}"
        resp = await self._client.get_raw(url, timeout=self._timeout)
        text = resp.text
        status = resp.status_code

        # Cloudflare challenge page — treat as miss, but note it might be
        # rate limiting rather than non-existence
        if "Just a moment..." in text or "challenges.cloudflare.com" in text:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                error="Cloudflare challenge — likely rate limited or blocked",
                profile_url=url,
            )

        # Non-existent: "PAGE NOT FOUND" is the canonical miss signal
        # but cloudflare sometimes intercepts before we see it
        if "PAGE NOT FOUND" in text or "page-not-found" in text.lower():
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                profile_url=url,
            )

        # If status is 404, definitely a miss
        if status == 404:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                profile_url=url,
            )

        # Real profile — extract from embedded JSON / meta tags
        # Medium embeds user data in the initial HTML as JSON-LD or in script tags

        # Title: "Display Name – Medium" or "Username – Medium"
        title_match = re.search(r"<title>([^<]+)</title>", text, re.IGNORECASE)
        display_name = identifier
        if title_match:
            title = title_match.group(1)
            # Strip " – Medium" or " - Medium" suffix
            for suffix in [" – Medium", " - Medium", " | Medium"]:
                if title.endswith(suffix):
                    candidate = title[: -len(suffix)].strip()
                    if candidate and candidate != identifier:
                        display_name = candidate
                        break

        # OG image for avatar
        avatar = _first_match_re(text, r'property=["\']og:image["\']\s+content=["\']([^"\']+)["\']')
        if not avatar:
            avatar = _first_match_re(text,
                r'<meta\s+name=["\']twitter:image["\']\s+content=["\']([^"\']+)["\']'
            )

        # Bio / description from meta
        bio = _first_match_re(text,
            r'<meta\s+name=["\']description["\']\s+content=["\']([^"\']+)["\']'
        )

        # Full name from JSON-LD or embedded data
        full_name = _first_match_re(text,
            r'"full_name"\s*:\s*"([^"]+)"'
        )
        if not full_name:
            full_name = _first_match_re(text,
                r'"displayName"\s*:\s*"([^"]+)"'
            )

        # Follower count
        follower_count = _safe_int(_first_match_re(text, r'"follower_count":\s*(\d+)'))
        if not follower_count:
            follower_count = _safe_int(_first_match_re(text, r'"followers":\s*(\d+)'))

        # Following count
        following_count = _safe_int(_first_match_re(text, r'"following_count":\s*(\d+)'))
        if not following_count:
            following_count = _safe_int(_first_match_re(text, r'"following":\s*(\d+)'))

        # Post count
        post_count = _safe_int(_first_match_re(text, r'"posts_count":\s*(\d+)'))
        if not post_count:
            post_count = _safe_int(_first_match_re(text, r'"postsCount":\s*(\d+)'))

        # Subscription count
        subscription_count = _safe_int(
            _first_match_re(text, r'"subscription_count":\s*(\d+)')
        )

        # User ID from URL or embedded data
        user_id_match = re.search(r'/@([^/?]+)', url)
        username = user_id_match.group(1) if user_id_match else identifier

        # Profile URL
        profile_url_match = re.search(
            r'<link\s+rel=["\']canonical["\']\s+href=["\']([^"\']+)["\']', text
        )
        profile_url = profile_url_match.group(1) if profile_url_match else url

        return SearchResult(
            platform_id=self.platform_id,
            platform_name=self.platform_name,
            exists=True,
            profile_url=profile_url,
            profile=ProfileFields(
                display_name=display_name,
                username=username,
                avatar_url=avatar,
                bio=bio,
                description=full_name,
                followers_count=follower_count,
                following_count=following_count,
                posts_count=post_count,
                extra={
                    "subscription_count": subscription_count,
                } if subscription_count else {},
            ),
        )
