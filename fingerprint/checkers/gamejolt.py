"""GameJolt checker — HTTP profile detection for indie game developer profiles."""
from __future__ import annotations

from fingerprint.checkers.base import AbstractBaseChecker, _first_match, _safe_int
from fingerprint.models import ProfileFields, SearchResult


class GameJoltChecker(AbstractBaseChecker):
    platform_id = "gamejolt"
    platform_name = "Game Jolt"

    async def check(self, identifier: str) -> SearchResult:
        # GameJolt profile URLs vary; try common patterns
        urls_to_try = [
            f"https://gamejolt.com/{identifier}",
            f"https://gamejolt.com/users/{identifier}",
            f"https://gamejolt.com/@{identifier}",
        ]
        for url in urls_to_try:
            resp = await self._client.get_raw(url, timeout=self._timeout)
            if resp.status_code == 404:
                continue  # Try next URL pattern
            if resp.status_code == 200:
                # Check if this is a real profile — look for user identifier in visible text
                # or profile keywords (Following/Followers/Joined/Bio)
                visible_text = resp.text  # Use full HTML; GameJolt serves profile content in body
                has_identifier = identifier.lower() in visible_text.lower()
                has_profile_signal = any(kw in visible_text.lower() for kw in ["following", "followers", "likes", "joined", "bio", "avatar", "profile"])
                if has_identifier or has_profile_signal:
                    # Extract display name from visible text (name appears before username, often in <h1> or first header)
                    title_match = _first_match(resp.text, r"<h1[^>]*>([^<]+)</h1>")
                    display_name = title_match or identifier
                    # Clean up extra whitespace/newlines from HTML extraction
                    display_name = display_name.replace("\n", " ").replace("\r", "").strip()
                    # If display name still contains the identifier, try splitting at the username pattern
                    if identifier.lower() in display_name.lower():
                        display_name = display_name.split("@")[0].strip() if "@" in display_name else display_name.split(identifier)[0].strip()
                    # Fallback: if display name is empty after split, keep identifier
                    if not display_name or display_name == identifier:
                        display_name = identifier
                    avatar = _first_match(resp.text, r'<img[^>]*src="([^"]+)"[^>]*alt="avatar"')
                    if not avatar:
                        avatar = _first_match(resp.text, r'<img[^>]*class="avatar"[^>]*src="([^"]+)"')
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
                else:
                    # Generic page (likely real profile but generic title) — treat cautiously as miss unless identifier is clearly present
                    pass

        # All URL patterns returned 404 or generic pages without profile-specific signal
        # Try the first URL for the miss result URL (most standard)
        return SearchResult(
            platform_id=self.platform_id,
            platform_name=self.platform_name,
            exists=False,
            profile_url=urls_to_try[0],
            error="No working profile URL pattern found (tested /, /users/, /@ patterns)",
        )
