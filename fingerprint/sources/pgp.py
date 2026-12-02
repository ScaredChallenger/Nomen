"""PGP public-key lookups over HKP keyservers.

Queries keys.openpgp.org and keyserver.ubuntu.com (HKP index endpoint) and
returns the uids, emails and key ids the keyserver indexes for a name or
domain.

Accuracy limits: the index HTML is scraped (no stable JSON keyserver API), so
a keyserver markup change breaks parsing; only keys uploaded to these
keyservers are returned, not every key for a name or domain.
Every network call is wrapped: failures return {"error": ...} and never raise.
"""

from __future__ import annotations

import html
import re
import urllib.parse
from datetime import datetime, timezone
from typing import Any

import httpx

USER_AGENT = "Nomen/0.1 (self-hosted identity intelligence)"
KEYSERVERS = [
    "https://keys.openpgp.org/pks/lookup",
    "https://keyserver.ubuntu.com/pks/lookup",
]

ROW_RE = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S | re.I)
KEYID_RE = re.compile(r"search=0x([0-9A-Fa-f]{8,16})", re.I)
EMAIL_RE = re.compile(r"<([^<>@\s]+@[^<>@\s]+)>")
PUB_RE = re.compile(r"^pub:([0-9A-Fa-f]{8,}):", re.I)
UID_RE = re.compile(r"^uid:(.+):(\d+)::\s*$", re.I)
TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")


def _stamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


async def _fetch(url: str) -> tuple[str | None, str | None]:
    """GET url; (text, None) on success, (None, error) otherwise. Never raises."""
    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(20.0, connect=10.0),
            headers={"User-Agent": USER_AGENT},
            follow_redirects=True,
        ) as client:
            resp = await client.get(url)
            if resp.status_code in (403, 429):
                return None, "rate_limited"
            resp.raise_for_status()
            return resp.text, None
    except Exception as exc:
        return None, f"{type(exc).__name__}: {exc}"


def _parse_mr_lines(text: str, limit: int) -> tuple[list[dict[str, Any]], list[str]]:
    """Parse SKS options=mr line format: pub:/uid: lines."""
    limit = max(1, min(limit, 100))
    uids: list[dict[str, Any]] = []
    emails: list[str] = []
    seen: set[str] = set()
    current_key = ""
    for raw in text.splitlines():
        line = raw.strip()
        m = PUB_RE.match(line)
        if m:
            fp = m.group(1).upper()
            current_key = fp[-16:] if len(fp) >= 16 else fp
            continue
        m = UID_RE.match(line)
        if not m:
            continue
        plain = WS_RE.sub(" ", html.unescape(m.group(1))).strip(" -|:;")
        if not plain or plain in seen:
            continue
        seen.add(plain)
        found = EMAIL_RE.findall(plain)
        uids.append({"uid": plain, "emails": found, "key_id": current_key, "source": "pks"})
        emails.extend(found)
        if len(uids) >= limit:
            break
    return uids, emails


def _parse_html_rows(text: str, limit: int) -> tuple[list[dict[str, Any]], list[str]]:
    """Fallback: scrape HTML <tr> rows from a keyserver index page."""
    limit = max(1, min(limit, 100))
    uids: list[dict[str, Any]] = []
    emails: list[str] = []
    seen: set[str] = set()
    for row in ROW_RE.findall(text):
        m = KEYID_RE.search(row)
        key_id = m.group(1).upper() if m else ""
        plain = WS_RE.sub(" ", html.unescape(TAG_RE.sub(" ", row))).strip(" -|:;")
        if key_id and plain.startswith(key_id):
            plain = plain[len(key_id):].strip(" /:")
        if not plain or plain in seen:
            continue
        seen.add(plain)
        found = EMAIL_RE.findall(plain)
        uids.append({"uid": plain, "emails": found, "key_id": key_id, "source": "pks"})
        emails.extend(found)
        if len(uids) >= limit:
            break
    return uids, emails


async def by_name(name: str, limit: int = 20) -> dict:
    """HKP index search for a person name. Shape: {uids, emails, source, fetched_at}."""
    limit = max(1, min(int(limit), 100))
    name = name.strip()
    if not name:
        return {"error": "empty_name", "source": "pks", "fetched_at": _stamp()}
    query = urllib.parse.quote(name, safe="")
    last_error: str | None = None
    for base in KEYSERVERS:
        url = f"{base}?op=index&search={query}&options=mr"
        text, error = await _fetch(url)
        if error:
            last_error = error
            continue
        if text is None:
            last_error = last_error or "empty_response"
            continue
        uids, emails = _parse_mr_lines(text, limit)
        if not uids:
            uids, emails = _parse_html_rows(text, limit)
        return {
            "uids": uids,
            "emails": sorted(set(emails)),
            "source": base,
            "fetched_at": _stamp(),
        }
    return {"error": last_error or "lookup_failed", "source": "pks", "fetched_at": _stamp()}


async def by_domain(domain: str, limit: int = 50) -> dict:
    """HKP index search for a domain; keeps uids/emails matching @domain.
    Shape: {uids, emails, source, fetched_at} (same as by_name)."""
    limit = max(1, min(int(limit), 100))
    domain = domain.strip().lower()
    if not domain:
        return {"error": "empty_domain", "source": "pks", "fetched_at": _stamp()}
    query = urllib.parse.quote(domain, safe="")
    last_error: str | None = None
    for base in KEYSERVERS:
        url = f"{base}?op=index&search={query}&options=mr"
        text, error = await _fetch(url)
        if error:
            last_error = error
            continue
        if text is None:
            last_error = last_error or "empty_response"
            continue
        uids, _ = _parse_mr_lines(text, limit * 3)
        if not uids:
            uids, _ = _parse_html_rows(text, limit * 3)
        want = [u for u in uids if domain in u["uid"].lower()]
        emails: list[str] = []
        for u in want:
            for e in u["emails"]:
                if e.lower().endswith("@" + domain) and e not in emails:
                    emails.append(e)
        return {
            "uids": want[:limit],
            "emails": emails,
            "source": base,
            "fetched_at": _stamp(),
        }
    return {"error": last_error or "lookup_failed", "source": "pks", "fetched_at": _stamp()}
