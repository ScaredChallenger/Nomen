"""Reddit checker — old.reddit HTTP."""

from __future__ import annotations

import re

from fingerprint.checkers.base import AbstractBaseChecker, _first_match, _safe_int
from fingerprint.models import ProfileFields, SearchResult


class RedditChecker(AbstractBaseChecker):
    platform_id = "reddit"
    platform_name = "Reddit"

    async def check(self, identifier: str) -> SearchResult:
        url = f"https://old.reddit.com/user/{identifier}"
        resp = await self.get(url)

        text = resp.text

        # Non-existent users on old.reddit get a login wall or "user does not exist"
        if "you must be logged in" in text.lower() and "user" in text.lower():
            # Could be a real user requiring login — ambiguous case
            # Fallback: check if there's any profile data in the HTML
            pass

        # Explicit "does not exist" markers
        if "user does not exist" in text.lower() or "no such user" in text.lower():
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                profile_url=f"https://old.reddit.com/user/{identifier}",
            )

        # Check for karma counts which only appear on real profiles
        post_karma = _safe_int(_first_match(text, r'post karma.*?(\d[\d,]*)', re.IGNORECASE))
        comment_karma = _safe_int(_first_match(text, r'comment karma.*?(\d[\d,]*)', re.IGNORECASE))

        if post_karma is None and comment_karma is None:
            # No karma found — might be deleted account or non-existent
            # Check for the "created" date which appears on real profiles
            created = _first_match(text, r'(\d+\s+\w+\s+years?\s+ago|ago|minutes? ago|hours? ago)')
            if not created:
                return SearchResult(
                    platform_id=self.platform_id,
                    platform_name=self.platform_name,
                    exists=False,
                    profile_url=f"https://old.reddit.com/user/{identifier}",
                )

        # Real profile
        display_name = identifier
        m = re.search(r'class="persona-name"[^>]*>\s*<[^>]*>\s*([^<]+)', text)
        if m:
            display_name = m.group(1).strip()

        avatar = _first_match(text, r'class="persona-avatar"[^>]*src="([^"]+)"')

        # Account age
        account_age = _first_match(text, r'(\d+\s+years?\s+ago|\d+\s+months?\s+ago|\d+\s+days?\s+ago)')

        return SearchResult(
            platform_id=self.platform_id,
            platform_name=self.platform_name,
            exists=True,
            profile_url=f"https://old.reddit.com/user/{identifier}",
            profile=ProfileFields(
                display_name=display_name,
                username=identifier,
                avatar_url=avatar,
                followers_count=comment_karma,
                following_count=post_karma,
                posts_count=None,
                created_at=account_age,
            ),
        )
