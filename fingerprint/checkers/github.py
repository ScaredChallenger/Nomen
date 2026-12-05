"""GitHub checker — HTTP scrape. Fixed regex for current GitHub HTML."""

from __future__ import annotations

import os
import re

import httpx

from fingerprint.checkers.base import AbstractBaseChecker, _safe_int
from fingerprint.constants import DEFAULT_HTTP_TIMEOUT
from fingerprint.models import ProfileFields, SearchResult


class GitHubChecker(AbstractBaseChecker):
    platform_id = "github"
    platform_name = "GitHub"

    async def check(self, identifier: str) -> SearchResult:
        token = os.environ.get("GITHUB_TOKEN")
        if token:
            return await self._check_api(identifier, token)
        return await self._check_http(identifier)

    async def _check_api(self, identifier: str, token: str) -> SearchResult:
        url = f"https://api.github.com/users/{identifier}"
        try:
            async with httpx.AsyncClient(timeout=DEFAULT_HTTP_TIMEOUT, follow_redirects=True) as client:
                resp = await client.get(
                    url,
                    headers={
                        "Authorization": f"token {token}",
                        "User-Agent": "Fingerprint/0.1.0",
                    },
                )
            if resp.status_code == 404:
                return SearchResult(
                    platform_id=self.platform_id,
                    platform_name=self.platform_name,
                    exists=False,
                    profile_url=f"https://github.com/{identifier}",
                )
            data = resp.json()
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=True,
                profile_url=f"https://github.com/{identifier}",
                profile=ProfileFields(
                    display_name=data.get("name"),
                    username=data.get("login"),
                    avatar_url=data.get("avatar_url"),
                    followers_count=_safe_int(str(data.get("followers"))),
                    following_count=_safe_int(str(data.get("following"))),
                    public_repos_count=data.get("public_repos"),
                    public_gists_count=data.get("public_gists"),
                    created_at=data.get("created_at"),
                    location=data.get("location"),
                    website=data.get("blog") or data.get("website_url"),
                ),
            )
        except httpx.HTTPStatusError:
            return await self._check_http(identifier)

    async def _check_http(self, identifier: str) -> SearchResult:
        url = f"https://github.com/{identifier}"
        resp = await self._client.get_raw(url, timeout=self._timeout)
        text = resp.text
        status = resp.status_code

        # 404 detection: plain "Not Found" page
        if "Not Found" in text and status == 404:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                profile_url=url,
            )

        # If we got a 404 status but no "Not Found" text, still a miss
        if status == 404:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                profile_url=url,
            )

        # Real profile detected — extract fields
        # Title: "Ruby on Rails · GitHub" or "username · GitHub"
        title_match = re.search(r"<title>([^<]+)</title>", text, re.IGNORECASE)
        display_name = identifier
        if title_match:
            title = title_match.group(1)
            if " · GitHub" in title:
                display_name = title.replace(" · GitHub", "").strip()

        # Avatar from og:image
        avatar = _first_match_re(text, r'property=["\']og:image["\']\s+content=["\']([^"\']+)["\']')

        # Description / bio from meta description
        bio = _first_match_re(text, r'<meta\s+name=["\']description["\']\s+content=["\']([^"\']+)["\']')

        # Location from JSON in the page (React/Next.js embedded data)
        location = _first_match_re(text, r'"location"\s*:\s*"([^"]+)"')

        # Website from JSON
        website = _first_match_re(text, r'"url"\s*:\s*"([^"]+)"')
        if website and website in ("https://github.com", "https://github.com/", url):
            website = None

        # Follower/following/repo counts — these live in JSON embedded in the page
        # Pattern: "followers":{"totalCount":1234} or srwd metadata
        followers = _safe_int(_first_match_re(text, r'"followers":\s*\{[^}]*"totalCount":\s*(\d+)'))
        if not followers:
            followers = _safe_int(_first_match_re(text, r'"followersCount":\s*(\d+)'))
        if not followers:
            followers = _safe_int(_first_match_re(text, r'href="[^"]*followers[^"]*"[^>]*>([\d,]+)<'))

        following = _safe_int(_first_match_re(text, r'"following":\s*\{[^}]*"totalCount":\s*(\d+)'))
        if not following:
            following = _safe_int(_first_match_re(text, r'"followingCount":\s*(\d+)'))
        if not following:
            following = _safe_int(_first_match_re(text, r'href="[^"]*following[^"]*"[^>]*>([\d,]+)<'))

        repos = _safe_int(_first_match_re(text, r'"publicRepoCount":\s*(\d+)'))
        if not repos:
            repos = _safe_int(_first_match_re(text, r'"public_repos":\s*(\d+)'))
        if not repos:
            repos = _safe_int(_first_match_re(text, r'href="[^"]*repositories[^"]*"[^>]*>([\d,]+)<'))

        # Created at — from JSON or "Joined" text
        created_at = _first_match_re(text, r'"createdAt"\s*:\s*"([^"]+)"')
        if not created_at:
            created_at = _first_match_re(text, r'(?:created|joined)[^<>]*</[^>]+>\s*([^<]+)')

        # Gists
        gists = _safe_int(_first_match_re(text, r'"publicGistsCount":\s*(\d+)'))
        if not gists:
            gists = _safe_int(_first_match_re(text, r'"public_gists":\s*(\d+)'))

        return SearchResult(
            platform_id=self.platform_id,
            platform_name=self.platform_name,
            exists=True,
            profile_url=url,
            profile= ProfileFields(
                display_name=display_name,
                username=identifier,
                avatar_url=avatar,
                bio=bio,
                location=location,
                website=website,
                followers_count=followers,
                following_count=following,
                public_repos_count=repos,
                public_gists_count=gists,
                created_at=created_at,
            ),
        )


def _first_match_re(text: str, pattern: str) -> str | None:
    m = re.search(pattern, text)
    return m.group(1) if m else None
