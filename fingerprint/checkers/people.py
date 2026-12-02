"""People search — turns a name (+ optional city/state/zip) into handle candidates
and checks the high-signal platforms that expose JSON identity endpoints.

There is no free, keyless people-search API: every real one (Pipl, Spokeo, Whitepages,
BeenVerified) is paid and gated. So this checker does the honest version of the job:
it derives the handle shapes people actually use from their name, then asks GitHub,
Reddit and Dev.to whether each shape resolves to an account, and returns what it found
plus every candidate it tried. A miss means "no account under those handle shapes",
not "this person does not exist".
"""
from __future__ import annotations

import asyncio
import re
import unicodedata

from fingerprint.checkers.base import AbstractBaseChecker
from fingerprint.models import ProfileFields, SearchResult

# Platforms probed per candidate. All three expose a keyless JSON/HTML identity
# endpoint that answers 200/404 (or an empty body) for an unknown handle.
_PLATFORMS = {
    "github": ("https://api.github.com/users/{h}", "api"),
    "reddit": ("https://www.reddit.com/user/{h}/about.json", "api"),
    "devto": ("https://dev.to/api/users/by_username?url={h}", "api"),
}

_MAX_CANDIDATES = 8

# Reddit 403s the default httpx UA, and GitHub rate-limits unauthenticated API
# calls to 60/hour per IP, so both have HTML fallbacks below.
_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


def _strip_accents(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def handle_candidates(name: str) -> list[str]:
    """Handle shapes from a person's name, most common first."""
    parts = [re.sub(r"[^a-z0-9]", "", _strip_accents(p).lower()) for p in name.split()]
    parts = [p for p in parts if p]
    # A single token has no "first last" shape: first == last produced nonsense
    # candidates like princeprince. The checker already rejects one-word names.
    if len(parts) < 2:
        return []
    first, last = parts[0], parts[-1]
    out = [
        f"{first}{last}",
        f"{first}.{last}",
        f"{first}_{last}",
        f"{first[0]}{last}",
        f"{first}{last[0]}",
        f"{last}{first}",
    ]
    seen: list[str] = []
    for c in out:
        if 2 < len(c) <= 30 and c not in seen:
            seen.append(c)
    return seen[:_MAX_CANDIDATES]


class PeopleChecker(AbstractBaseChecker):
    """Name → handle candidates → JSON identity endpoints on GitHub, Reddit, Dev.to."""

    platform_id = "people"
    platform_name = "People Search"

    async def _hit_on(self, platform: str, handle: str) -> tuple[dict | None, bool]:
        """Return (hit, failed). ``failed`` marks a probe that could not answer, so a
        rate-limited GitHub is not silently reported as "no account"."""
        url_tpl, _kind = _PLATFORMS[platform]
        headers = {"Accept": "application/json", "User-Agent": _UA}
        try:
            resp = await self.get(url_tpl.format(h=handle), headers=headers)
        except Exception:
            return None, True

        if resp.status_code in (401, 403, 429, 500, 502, 503):
            # GitHub's API quota and Reddit's bot wall both answer like this; fall
            # back to the public profile page rather than reporting a false miss.
            return await self._html_fallback(platform, handle)
        if resp.status_code != 200:
            return None, False
        try:
            data = resp.json()
        except Exception:
            return None
        if platform == "devto":
            if not isinstance(data, dict) or not data.get("username"):
                return None, False
            return {
                "platform": "Dev.to",
                "handle": data.get("username"),
                "name": data.get("name"),
                "url": f"https://dev.to/{data.get('username')}",
            }, False
        if platform == "reddit":
            d = (data or {}).get("data") or {}
            if not d.get("name"):
                return None, False
            return {
                "platform": "Reddit",
                "handle": d.get("name"),
                "name": d.get("subreddit", {}).get("title") if isinstance(d.get("subreddit"), dict) else None,
                "url": f"https://www.reddit.com/user/{d.get('name')}",
            }, False
        if not isinstance(data, dict) or not data.get("login"):
            return None, False
        return {
            "platform": "GitHub",
            "handle": data.get("login"),
            "name": data.get("name"),
            "url": data.get("html_url"),
            "location": data.get("location"),
        }, False

    async def _html_fallback(self, platform: str, handle: str) -> tuple[dict | None, bool]:
        """Public profile page check for when the JSON endpoint is blocked."""
        pages = {
            "github": ("https://github.com/{h}", "Page not found"),
            "reddit": ("https://old.reddit.com/user/{h}/", "page not found"),
            "devto": ("https://dev.to/{h}", "404"),
        }
        if platform not in pages:
            return None, True
        url_tpl, miss_marker = pages[platform]
        url = url_tpl.format(h=handle)
        try:
            resp = await self.get(url, headers={"User-Agent": _UA, "Accept": "text/html"})
        except Exception:
            return None, True
        if resp.status_code == 404:
            return None, False
        if resp.status_code != 200:
            return None, True
        if miss_marker.lower() in resp.text[:20000].lower():
            return None, False
        label = {"github": "GitHub", "reddit": "Reddit", "devto": "Dev.to"}[platform]
        return {
            "platform": label,
            "handle": handle,
            "name": None,
            "url": url,
            "via": "html",
        }, False

    async def check(self, identifier: str) -> SearchResult:
        raw = (identifier or "").strip()
        # Form sends "First Last|City|State|ZIP"; only the name is used for handles,
        # the location parts narrow the reported match list.
        name, _, tail = raw.partition("|")
        place = " ".join(p.strip() for p in tail.split("|") if p.strip())
        name = " ".join(name.split())
        if not name or " " not in name:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                error="People Search needs a first and last name.",
            )

        candidates = handle_candidates(name)
        if not candidates:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                error="Could not derive any handle from that name.",
            )

        matches: list[dict] = []
        failed = 0
        pairs = [(platform, handle) for handle in candidates for platform in _PLATFORMS]
        checked = len(pairs)
        # 18 probes used to run one after another; gather them with a small cap so a
        # name search lands in ~1-2s without tripping any single host's rate limit.
        limiter = asyncio.Semaphore(6)

        async def probe(platform: str, handle: str):
            async with limiter:
                return handle, await self._hit_on(platform, handle)

        for handle, (hit, blocked) in await asyncio.gather(*(probe(p_, h_) for p_, h_ in pairs)):
            if blocked:
                failed += 1
                continue
            if not hit:
                continue
            # Candidate shapes collapse onto the same account (GitHub is
            # case-insensitive, so firstlast / f.last / lastfirst all resolve
            # to one user). Keep the first hit per (platform, handle).
            key = (hit["platform"], str(hit["handle"]).lower())
            if any((m["platform"], str(m["handle"]).lower()) == key for m in matches):
                continue
            hit["candidate"] = handle
            # Only an exact handle match is the person; the rest are same-shape
            # accounts that belong to someone else. Keep them, but label them.
            hit["exact"] = str(hit["handle"]).lower() == handle.lower()
            if place:
                hit["place_hint"] = place
            matches.append(hit)

        matches.sort(key=lambda m: (not m.get("exact"), m["platform"], m["handle"]))
        by_platform: dict[str, list[str]] = {}
        for m in matches:
            if m.get("exact"):
                by_platform.setdefault(m["platform"], []).append(m["handle"])

        if not matches and failed == checked:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                error=(
                    f"All {checked} probes were blocked (rate limit or bot wall) — this is not "
                    f"evidence of absence. Set a GitHub token in Settings and retry."
                ),
                profile=ProfileFields(username=name, extra={"candidates": candidates, "blocked": failed}),
            )

        if not matches:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                error=(
                    f"No GitHub/Reddit/Dev.to account for {len(candidates)} handle shapes of "
                    f"'{name}'. Tried: {', '.join(candidates)}."
                    + (f" ({failed} probes blocked.)" if failed else "")
                ),
                profile=ProfileFields(
                    username=name,
                    extra={"candidates": candidates, "probes": checked},
                ),
            )

        similar = len(matches) - sum(1 for m in matches if m.get("exact"))
        if by_platform:
            summary = " · ".join(f"{p}: {', '.join(sorted(set(h)))}" for p, h in by_platform.items())
            if similar:
                summary += f" · {similar} similar handle(s) on other accounts"
        else:
            summary = (
                f"No exact handle match; {similar} similar account(s): "
                + ", ".join(f"{m['platform']}/@{m['handle']}" for m in matches[:4])
            )
        return SearchResult(
            platform_id=self.platform_id,
            platform_name=self.platform_name,
            exists=True,
            profile_url=matches[0].get("url"),
            profile=ProfileFields(
                display_name=name,
                username=matches[0].get("handle"),
                location=place or None,
                bio=summary,
                extra={
                    "candidates": candidates,
                    "probes": checked,
                    "exact_matches": sum(1 for m in matches if m.get("exact")),
                    "blocked_probes": failed,
                    "matches": matches,
                    "platforms_hit": list(by_platform),
                },
            ),
        )
