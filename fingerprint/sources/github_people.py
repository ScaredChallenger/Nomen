"""GitHub people lookups via api.github.com with a github.com HTML fallback.

Unauthenticated access is rate limited (search: 10 req/min, core: 60/hr).
403/429 is reported as "rate_limited" and never raises; search_name degrades
to scraping github.com/search when the API is rate limited.

Accuracy limits: public commit author emails are only visible while they
appear in recent public events; profiles without a public email return none.
"""

from __future__ import annotations

import asyncio

import re
import urllib.parse
from datetime import datetime, timezone
from typing import Any

import httpx

USER_AGENT = "Nomen/0.1 (self-hosted identity intelligence)"
API = "https://api.github.com"
HTML = "https://github.com"

LINK_RE = re.compile(r'href="/([A-Za-z0-9][A-Za-z0-9-]{0,38})"')
SKIP = {
    "signup", "about", "features", "business", "explore", "pricing",
    "marketplace", "topics", "collections", "login", "logout", "new",
    "organizations", "site", "admin", "security", "status", "gist",
}

_USER_KEYS = (
    "login", "name", "company", "location", "blog", "email", "created_at", "html_url",
)


def _stamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


async def _request(path: str) -> tuple[Any, str | None]:
    """JSON GET; (data, None) on success, (None, error) otherwise. Never raises."""
    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(20.0, connect=10.0),
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "application/vnd.github+json",
            },
        ) as client:
            resp = await client.get(f"{API}{path}")
            if resp.status_code in (403, 429):
                return None, "rate_limited"
            if resp.status_code == 401:
                return None, "unauthenticated"
            if resp.status_code == 404:
                return None, "not_found"
            resp.raise_for_status()
            return resp.json(), None
    except Exception as exc:
        return None, f"{type(exc).__name__}: {exc}"


def _user_record(data: dict[str, Any]) -> dict[str, Any]:
    return {k: data.get(k) for k in _USER_KEYS}


async def _html_search_users(name: str, limit: int) -> list[dict[str, Any]]:
    """Scrape github.com/search?q=...&type=users when the API is rate limited."""
    try:
        query = urllib.parse.quote(name, safe="")
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(20.0, connect=10.0),
            headers={"User-Agent": USER_AGENT},
        ) as client:
            resp = await client.get(f"{HTML}/search?q={query}&type=users")
            if resp.status_code not in (200, 302):
                return []
            text = resp.text
    except Exception:
        return []
    users: list[dict[str, Any]] = []
    seen: set[str] = set()
    for m in LINK_RE.finditer(text):
        login = m.group(1)
        if login in SKIP or login in seen:
            continue
        seen.add(login)
        users.append(
            {
                "login": login,
                "name": None,
                "company": None,
                "location": None,
                "blog": None,
                "email": None,
                "created_at": None,
                "html_url": f"{HTML}/{login}",
            }
        )
        if len(users) >= limit:
            break
    return users


async def search_name(name: str, limit: int = 10) -> dict:
    """Search users by name. Shape: {users: [{login,name,company,location,blog,email,created_at,html_url}], source, fetched_at}."""
    limit = max(1, min(int(limit), 100))
    name = name.strip()
    if not name:
        return {"error": "empty_name", "source": "github", "fetched_at": _stamp()}
    path = f"/search/users?q={urllib.parse.quote(name, safe='')}&per_page={limit}"
    data, error = await _request(path)
    if data is not None:
        users = [_user_record(item) for item in data.get("items", [])[:limit]]
        return {"users": users, "source": API + path, "fetched_at": _stamp()}
    if error == "rate_limited":
        users = await _html_search_users(name, limit)
        result: dict[str, Any] = {
            "users": users,
            "source": f"{HTML}/search?q={urllib.parse.quote(name)}&type=users",
            "fetched_at": _stamp(),
        }
        if not users:
            result["error"] = "rate_limited"
        return result
    return {"error": error or "lookup_failed", "source": "github", "fetched_at": _stamp()}


async def _html_org_members(org: str, limit: int) -> list[dict[str, Any]]:
    """Scrape github.com/orgs/{org}/people when the API is rate limited."""
    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(20.0, connect=10.0),
            headers={"User-Agent": USER_AGENT},
        ) as client:
            resp = await client.get(f"{HTML}/orgs/{urllib.parse.quote(org, safe='')}/people")
            if resp.status_code not in (200, 302):
                return []
            text = resp.text
    except Exception:
        return []
    users: list[dict[str, Any]] = []
    seen: set[str] = set()
    for m in LINK_RE.finditer(text):
        login = m.group(1)
        if login in SKIP or login in seen:
            continue
        seen.add(login)
        users.append(
            {
                "login": login,
                "name": None,
                "company": None,
                "location": None,
                "blog": None,
                "email": None,
                "created_at": None,
                "html_url": f"{HTML}/{login}",
            }
        )
        if len(users) >= limit:
            break
    return users


async def org_members(org: str, limit: int = 50) -> dict:
    """Members of a GitHub org, enriched with public profile fields.
    Shape: {users: [...]}, source, fetched_at."""
    limit = max(1, min(int(limit), 100))
    org = org.strip()
    if not org:
        return {"error": "empty_org", "source": "github", "fetched_at": _stamp()}
    path = f"/orgs/{urllib.parse.quote(org, safe='')}/members?per_page={limit}"
    data, error = await _request(path)
    if data is None:
        if error == "rate_limited":
            users = await _html_org_members(org, limit)
            result: dict[str, Any] = {
                "users": users,
                "source": f"{HTML}/orgs/{org}/people",
                "fetched_at": _stamp(),
            }
            if not users:
                result["error"] = "rate_limited"
            return result
        return {"error": error or "lookup_failed", "source": "github", "fetched_at": _stamp()}
    # Detail lookups used to run one after another: 50 members cost 28s. Fetch
    # them concurrently, and cap how many get enriched so the card stays usable
    # (the rest keep the fields the members endpoint already returned).
    members = data[:limit]
    detail_cap = min(len(members), 25)
    limiter = asyncio.Semaphore(8)

    async def enrich(index: int, member: dict) -> dict:
        login = member.get("login")
        record = _user_record(member)
        if not login or index >= detail_cap:
            return record
        async with limiter:
            detail, _ = await _request(f"/users/{urllib.parse.quote(login, safe='')}")
        if detail is not None:
            record = _user_record(detail)
            record["login"] = login
        return record

    users = list(await asyncio.gather(*(enrich(i, m) for i, m in enumerate(members))))
    return {"users": users, "source": API + path,
            "enriched": detail_cap, "fetched_at": _stamp()}


async def commit_emails(login: str, limit: int = 20) -> dict:
    """Author emails from recent public push events. Shape: {emails, source, fetched_at}."""
    limit = max(1, min(int(limit), 200))
    login = login.strip()
    if not login:
        return {"error": "empty_login", "source": "github", "fetched_at": _stamp()}
    emails: list[str] = []
    seen: set[str] = set()
    page = 1
    while len(emails) < limit and page <= 5:
        data, error = await _request(
            f"/users/{urllib.parse.quote(login, safe='')}/events/public"
            f"?per_page=100&page={page}"
        )
        if data is None:
            return {
                "emails": emails,
                "error": error or "lookup_failed",
                "source": API + f"/users/{login}/events/public",
                "fetched_at": _stamp(),
            }
        if not isinstance(data, list) or not data:
            break
        for event in data:
            if event.get("type") != "PushEvent":
                continue
            for commit in event.get("payload", {}).get("commits", []):
                email = (commit.get("author") or {}).get("email")
                if email and email not in seen:
                    seen.add(email)
                    emails.append(email)
                    if len(emails) >= limit:
                        break
            if len(emails) >= limit:
                break
        page += 1
    return {
        "emails": emails,
        "source": API + f"/users/{login}/events/public",
        "fetched_at": _stamp(),
    }
