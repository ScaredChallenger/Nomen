"""Pixiv checker — HTTP. Confirmed: real=200/title=username - pixiv, fake=404."""

from __future__ import annotations

import html
import re

from fingerprint.checkers.base import AbstractBaseChecker, _first_match, _safe_int
from fingerprint.models import ProfileFields, SearchResult


class PixivChecker(AbstractBaseChecker):
    platform_id = "pixiv"
    platform_name = "Pixiv"

    async def check(self, identifier: str) -> SearchResult:
        url = f"https://pixiv.net/en/users/{identifier}"
        resp = await self._client.get_raw(url, timeout=self._timeout)
        text = resp.text
        status = resp.status_code

        # Fake: 404 page
        if status == 404:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                profile_url=url,
            )

        # Extract and decode title
        title_raw = _first_match(text, r'<title[^>]*>([^<]+)</title>') or ""
        title = html.unescape(title_raw).strip()

        # Fake marker: Japanese not-found page title
        if title == "イラストコミュニケーションサービス[pixiv]":
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                profile_url=url,
            )

        # Real: title contains " - pixiv"
        if " - pixiv" in title:
            display_name = title.split(" - pixiv", 1)[0].strip()
        else:
            # 200 but unexpected title — treat as miss
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                profile_url=url,
            )

        # Avatar from og:image
        avatar = _first_match(
            text,
            r'<meta[^>]*property=["\']og:image["\'][^>]*content=["\']([^"\']+)["\']',
        )
        if not avatar:
            avatar = _first_match(
                text,
                r'<meta[^>]*name=["\']twitter:image["\'][^>]*content=["\']([^"\']+)["\']',
            )

        # Bio from meta description
        bio = _first_match(
            text,
            r'<meta[^>]*name=["\']description["\'][^>]*content=["\']([^"\']+)["\']',
        )

        # Canonical URL
        canonical = _first_match(
            text,
            r'<link[^>]*rel=["\']canonical["\'][^>]*href=["\']([^"\']+)["\']',
        )

        # Stats from embedded JSON or page
        illust_count = _safe_int(_first_match(text, r'"illusts"\s*:\s*\{[^}]*"count"\s*:\s*(\d+)'))
        if not illust_count:
            illust_count = _safe_int(
                _first_match(text, r'"publicIllustsCount"\s*:\s*(\d+)')
            )
        if not illust_count:
            illust_count = _safe_int(
                _first_match(text, r'(\d+)\s+illust[s]?[^\d]')
            )

        manga_count = _safe_int(_first_match(text, r'"manga"\s*:\s*\{[^}]*"count"\s*:\s*(\d+)'))
        if not manga_count:
            manga_count = _safe_int(_first_match(text, r'(\d+)\s+manga[s]?[^\d]'))

        novel_count = _safe_int(_first_match(text, r'"novels"\s*:\s*\{[^}]*"count"\s*:\s*(\d+)'))

        # Followers
        followers = _safe_int(_first_match(text, r'"follow_users_count"\s*:\s*(\d+)'))
        if not followers:
            followers = _safe_int(_first_match(text, r'(\d+)\s+followers'))

        # Following
        following = _safe_int(_first_match(text, r'"following_users_count"\s*:\s*(\d+)'))
        if not following:
            following = _safe_int(_first_match(text, r'(\d+)\s+following'))

        return SearchResult(
            platform_id=self.platform_id,
            platform_name=self.platform_name,
            exists=True,
            profile_url=canonical or url,
            profile=ProfileFields(
                display_name=display_name,
                username=identifier,
                avatar_url=avatar,
                bio=bio,
                extra={
                    "illust_count": illust_count,
                    "manga_count": manga_count,
                    "novel_count": novel_count,
                    "followers": followers,
                    "following": following,
                } if (illust_count or manga_count or followers or following) else {},
            ),
        )
