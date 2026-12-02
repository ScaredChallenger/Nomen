"""Something Awful checker — HTTP profile detection for SA forum profiles."""
from __future__ import annotations

from fingerprint.checkers.base import AbstractBaseChecker, _first_match, _safe_int
from fingerprint.models import ProfileFields, SearchResult


class SomethingAwfulChecker(AbstractBaseChecker):
    platform_id = "somethingawful"
    platform_name = "Something Awful"

    async def check(self, identifier: str) -> SearchResult:
        url = f"https://somethingawful.com/forum/profile/{identifier}"
        # Try the profile URL; if it returns a generic error, fall back to alternate patterns
        resp = await self._client.get_raw(url, timeout=self._timeout)

        # The site often returns 200 with "Something happened" for both real and fake users
        # Try alternate profile URL patterns before giving up
        if resp.status_code == 200 and ("Something happened" in resp.text or "error" in resp.text.lower()):
            # Try alternate URL: /member.php?action=profile (numeric/member lookup)
            alt_url = f"https://somethingawful.com/member.php?action=profile&userid={identifier}"
            alt_resp = await self._client.get_raw(alt_url, timeout=self._timeout)
            if alt_resp.status_code == 200 and "Something happened" not in alt_resp.text:
                resp = alt_resp
            else:
                # If still generic, assume profile doesn't exist cleanly
                return SearchResult(
                    platform_id=self.platform_id,
                    platform_name=self.platform_name,
                    exists=False,
                    profile_url=url,
                    error="Generic response — could not confirm profile",
                )

        if resp.status_code == 404 or (resp.status_code == 200 and ("does not exist" in resp.text or "not found" in resp.text.lower())):
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                profile_url=url,
            )

        # Real profile
        title = _first_match(resp.text, r"<title>([^<]+)</title>")
        display_name = title or identifier
        if ":" in str(display_name):
            display_name = display_name.split(":")[-1].strip()

        avatar = _first_match(
            resp.text,
            r'<img[^>]*src="([^"]+)"[^>]*alt="avatar"'
        )
        if not avatar:
            avatar = _first_match(resp.text, r'<img[^>]*class="avatar"[^>]*src="([^"]+)"')

        bio = _first_match(resp.text, r'<meta[^>]*name="description"[^>]*content="([^"]*)"')

        # Post count extraction (approximate — SA doesn't expose structured counts cleanly)
        posts_text = _first_match(resp.text, r"Posts?[:\s]*([\d,]+)")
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
