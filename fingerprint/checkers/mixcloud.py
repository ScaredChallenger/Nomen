"""Mixcloud checker — HTTP profile detection (similar real/fake response challenge)."""
from __future__ import annotations

from fingerprint.checkers.base import AbstractBaseChecker, _first_match, _safe_int
from fingerprint.models import ProfileFields, SearchResult


class MixcloudChecker(AbstractBaseChecker):
    platform_id = "mixcloud"
    platform_name = "Mixcloud"

    async def check(self, identifier: str) -> SearchResult:
        url = f"https://www.mixcloud.com/{identifier}"
        resp = await self._client.get_raw(url, timeout=self._timeout)

        # Mixcloud serves very similar pages for both real and fake users.
        # Try to distinguish by profile-specific content (avatar, bio text, post count signals).
        # If no clear profile-specific signal is present, return a cautious miss.
        title = _first_match(resp.text, r"<title>([^<]+)</title>")
        has_profile_signal = False

        # Profile-specific signals: avatar image URL, bio/description meta tag,
        # profile link patterns, or specific page structure
        avatar = _first_match(resp.text, r'<img[^>]*class="avatar"[^>]*src="([^"]+)"')
        if not avatar:
            avatar = _first_match(resp.text, r'<meta[^>]*property="og:image"[^>]*content="([^"]+)"')
        bio = _first_match(resp.text, r'<meta[^>]*name="description"[^>]*content="([^"]*)"')

        # Check for profile-specific text patterns (not generic homepage text)
        if title:
            # Filter out generic site titles
            generic_indicators = ["mixcloud", "discover", "listen", "upload", "music"]
            title_lower = str(title).lower()
            # If the title contains the username plus site branding, treat as profile
            if identifier.lower() in title_lower and any(ind in title_lower for ind in generic_indicators):
                # Mixed signal — not enough to confirm; check for bio/avatar as well
                if avatar or (bio and len(str(bio)) > 10):
                    has_profile_signal = True
                else:
                    # Without profile-specific content, cautious miss
                    return SearchResult(
                        platform_id=self.platform_id,
                        platform_name=self.platform_name,
                        exists=False,
                        profile_url=url,
                        error="Similar real/fake response — no distinguishing profile signal",
                    )
            elif identifier.lower() in title_lower and (avatar or (bio and len(str(bio)) > 5)):
                has_profile_signal = True

        if resp.status_code == 404:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                profile_url=url,
            )

        if has_profile_signal:
            display_name = identifier
            if title:
                # Try to extract a cleaner display name
                if ":" in str(title):
                    display_name = str(title).split(":")[-1].strip()
                elif "|" in str(title):
                    display_name = str(title).split("|")[0].strip()
                else:
                    display_name = str(title).strip()

            # Try to extract a follower/following/post count signal from HTML (approximate)
            posts_text = _first_match(resp.text, r'"track_count":\s*(\d+)')
            posts = _safe_int(posts_text) if posts_text else None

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
                    posts_count=posts,
                ),
            )
        else:
            # No clear distinguishing signal — return cautious miss with explanation
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                profile_url=url,
                error="Similar real/fake page content — no reliable profile signal",
            )
