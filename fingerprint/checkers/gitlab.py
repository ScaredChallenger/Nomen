"""GitLab checker — HTTP. 200 = exists, 404 = not found."""

from __future__ import annotations

import re

from fingerprint.checkers.base import AbstractBaseChecker, _first_match_re, _safe_int
from fingerprint.models import ProfileFields, SearchResult


class GitLabChecker(AbstractBaseChecker):
    platform_id = "gitlab"
    platform_name = "GitLab"

    async def check(self, identifier: str) -> SearchResult:
        url = f"https://gitlab.com/{identifier}"
        resp = await self._client.get_raw(url, timeout=self._timeout)
        text = resp.text
        status = resp.status_code

        if status == 404:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                profile_url=url,
            )

        title_match = re.search(r"<title>([^<]+)</title>", text, re.IGNORECASE)
        display_name = identifier
        if title_match:
            title = title_match.group(1)
            suffix = " | GitLab"
            if title.endswith(suffix):
                display_name = title[: -len(suffix)].strip()

        avatar = _first_match_re(text, r'property=["\']og:image["\']\s+content=["\']([^"\']+)["\']')

        bio = _first_match_re(text,
            r'<meta\s+name=["\']description["\']\s+content=["\']([^"\']+)["\']'
        )

        followers = _safe_int(_first_match_re(text, r'"followers_count":\s*(\d+)'))
        following = _safe_int(_first_match_re(text, r'"following_count":\s*(\d+)'))
        projects = _safe_int(_first_match_re(text, r'"public_projects_count":\s*(\d+)'))
        groups = _safe_int(_first_match_re(text, r'"public_groups_count":\s*(\d+)'))
        created = _first_match_re(text, r'"created_at":"([^"]+)"')
        location = _first_match_re(text,r'"location"\s*:\s*"([^"]+)"')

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
                followers_count=followers,
                following_count=following,
                public_repos_count=projects,
                extra={"groups_count": groups} if groups else {},
                created_at=created,
            ),
        )
