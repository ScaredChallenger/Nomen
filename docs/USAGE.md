# Fingerprint — Personal OSINT Search Engine

Async parallel username enumeration across social platforms.

## Quick Start

```bash
cd F:/Claude Projects/Fingerprints
pip install -r requirements.txt

# Search a username across all Tier 1 platforms
python -m fingerprint search taylorswift

# Export results
python -m fingerprint search taylorswift --json results.json --csv results.csv

# Search specific platforms only
python -m fingerprint search taylorswift --platforms github twitch youtube

# List all supported platforms
python -m fingerprint platforms

# Higher concurrency / longer timeout
python -m fingerprint search taylorswift --concurrency 20 --timeout 30
```

## Commands

### search

`python -m fingerprint search <query>`

Search for a username across all registered Tier 1 platforms (27 platforms). Results render as a colored terminal table sorted by latency (fastest first). **WARNING:** 14 of 27 checkers return false negatives due to a bug in `_first_match_re()` — see Known Limitations.

| Flag | Description | Default |
|---|---|---|
| `--json FILE` | Export results as JSON file | — |
| `--csv FILE` | Export results as CSV file | — |
| `--platforms ID...` | Limit to specific platform IDs | all Tier 1 |
| `--concurrency N` | Parallel checker slots | 15 |
| `--timeout SEC` | Per-check timeout in seconds | 15 |

**Exit codes:** 0 = at least one hit found; 1 = no hits.

### platforms

`python -m fingerprint platforms`

List all registered platforms with ID, name, tier, and check method.

## Architecture

```
fingerprint/
├── __init__.py       # version
├── __main__.py       # python -m fingerprint entrypoint
├── cli.py            # CLI: argparse + command dispatch
├── models.py         # Platform, SearchResult, SearchJob, ProfileFields
├── registry.py       # PLATFORMS list, TIER1_PLATFORM_IDS, checker registry
├── client.py         # Shared httpx AsyncClient (pooling, retries, UA, timeouts)
├── searcher.py       # Orchestrator: fan-out, semaphore, result streaming
├── formatters.py     # Terminal table (colored), JSON, CSV output
├── launcher.py       # Desktop launcher (customtkinter) — starts/stops dashboard
├── setup_shortcut.py # Windows shortcut + favicon generator
├── web/              # Web dashboard (FastAPI + Jinja2 + SSE)
│   ├── app.py        # FastAPI app, SSE streaming endpoint
│   ├── history.py    # SQLite search history
│   ├── templates/
│   │   ├── base.html
│   │   └── dashboard.html
│   └── static/
│       ├── css/style.css
│       ├── css/base.css
│       └── js/app.js
└── checkers/
    ├── __init__.py   # Imports all checkers + register_checker() calls
    ├── base.py       # AbstractBaseChecker, _safe_int, _first_match, _first_match_re (BROKEN)
    ├── github.py
    ├── bluesky.py
    ├── reddit.py
    ├── medium.py
    ├── devto.py
    ├── twitch.py
    ├── youtube.py
    ├── steam.py
    ├── soundcloud.py
    ├── behance.py
    ├── vimeo.py
    ├── linktree.py
    ├── carrd.py
    ├── domain.py
    ├── gitlab.py
    ├── hashnode.py
    ├── substack.py
    ├── dribbble.py
    ├── artstation.py
    ├── deviantart.py
    ├── goodreads.py
    ├── lastfm.py
    ├── tumblr.py
    ├── flipboard.py
    ├── tripadvisor.py
    ├── patreon.py
    ├── pixiv.py
    └── tier2.py      # 5 JS-rendered Tier 2 checkers (Twitter, Instagram, TikTok, LinkedIn, Facebook)
```

### Checker Interface

Every checker class has:

```python
class SomeChecker(AbstractBaseChecker):
    platform_id = "someplatform"     # unique ID matching registry
    platform_name = "Some Platform"  # human-readable name

    async def check(self, identifier: str) -> SearchResult:
        # Returns SearchResult(platform_id, platform_name, exists, ...)
```

The orchestrator creates one instance per platform, calls `check(identifier)`, collects results. It doesn't care how each checker works internally.

### Platform Registry

Platform definitions live in `registry.py`:

```python
Platform(
    id="github",
    name="GitHub",
    url_pattern="https://github.com/{identifier}",
    category="social",
    check_method="http",
    tier=1,
    auth_required=False,
    fields=["display_name", "avatar_url", "followers_count", ...],
    notes="...",
)
```

`TIER1_PLATFORM_IDS` controls which platforms run by default. To enable more, add the ID to this set AND ensure a checker module exists + is registered in `checkers/__init__.py`.

## Tier 1 — Registered Checkers (27 platforms)

All 27 IDs are in `TIER1_PLATFORM_IDS` and have registered checkers in `CHECKER_CLASSES`. The default `search` run exercises all 27.

**WARNING:** `_first_match_re()` in `base.py` is broken — it returns a function object instead of a string. 14 of 27 checkers call this helper and return false negatives for every matched profile. Only ~13 platforms give correct results in a default search. **Fix: restore the `return m.group(1) if m else None` line in `_first_match_re()`.**

### Social

| Platform | ID | Method | Auth | Notes |
|---|---|---|---|---|
| GitHub | `github` | HTTP + API | Optional token | API gives structured data, higher rate limits | ✅ Working |
| Bluesky | `bluesky` | PDS API (AT Protocol) | No | DNS TXT → PDS → getProfile | ✅ Working |
| Reddit | `reddit` | HTTP (old.reddit) | No | Karma counts for detection | ✅ Working |
| Medium | `medium` | HTTP | No | Cloudflare blocks some requests | ✅ Working |
| Dev.to | `devto` | HTTP | No | ⚠️ BROKEN — `_first_match_re()` returns function, false negatives |
| Twitch | `twitch` | HTTP content scan | No | Uses broadcaster_login JSON for detection | ✅ Working |
| YouTube | `youtube` | HTTP | No | 404 on non-existent channel handles | ✅ Working |
| SoundCloud | `soundcloud` | HTTP | No | ⚠️ BROKEN — `_first_match_re()` returns function, false negatives |
| Tumblr | `tumblr` | HTTP | No | ⚠️ BROKEN — `_first_match_re()` returns function, false negatives |
| Flipboard | `flipboard` | HTTP | No | ⚠️ BROKEN — `_first_match_re()` returns function, false negatives |
| Linktree | `linktree` | HTTP | No | Title-based detection | ✅ Working |
| Carrd | `carrd` | HTTP | No | One-page site builder | ✅ Working |

### Developer / Code

| Platform | ID | Method | Auth | Notes |
|---|---|---|---|---|
| GitLab | `gitlab` | HTTP | No | ⚠️ BROKEN — `_first_match_re()` returns function, false negatives |
| Hashnode | `hashnode` | HTTP | No | ⚠️ BROKEN — `_first_match_re()` returns function, false negatives |
| Substack | `substack` | HTTP | No | ⚠️ BROKEN — `_first_match_re()` returns function, false negatives |

### Video / Streaming

| Platform | ID | Method | Auth | Notes |
|---|---|---|---|---|
| YouTube | `youtube` | HTTP | No | Channel handle | ✅ Working |
| Twitch | `twitch` | HTTP content | No | See social section | ✅ Working |
| Vimeo | `vimeo` | HTTP | No | Title/content-based detection | ✅ Working |

### Audio / Music

| Platform | ID | Method | Auth | Notes |
|---|---|---|---|---|
| SoundCloud | `soundcloud` | HTTP | No | ⚠️ BROKEN — `_first_match_re()` returns function, false negatives |
| Pixiv | `pixiv` | HTTP title + og:image | No | ⚠️ BROKEN — `_first_match_re()` returns function, false negatives |
| Last.fm | `lastfm` | HTTP | No | ⚠️ BROKEN — `_first_match_re()` returns function, false negatives |

### Creative / Design / Art

| Platform | ID | Method | Auth | Notes |
|---|---|---|---|---|
| Behance | `behance` | HTTP | No | ⚠️ BROKEN — `_first_match_re()` returns function, false negatives |
| Dribbble | `dribbble` | HTTP | No | Design portfolio | ✅ Working |
| ArtStation | `artstation` | HTTP | No | ⚠️ BROKEN — `_first_match_re()` returns function, false negatives |
| DeviantArt | `deviantart` | HTTP | No | ⚠️ BROKEN — `_first_match_re()` returns function, false negatives |

### Publishing / Blogging

| Platform | ID | Method | Auth | Notes |
|---|---|---|---|---|
| Medium | `medium` | HTTP | No | See social section | ✅ Working |
| Substack | `substack` | HTTP | No | ⚠️ BROKEN — `_first_match_re()` returns function, false negatives |
| Hashnode | `hashnode` | HTTP | No | ⚠️ BROKEN — `_first_match_re()` returns function, false negatives |

### Commerce / Marketplace

| Platform | ID | Method | Auth | Notes |
|---|---|---|---|---|
| Patreon | `patreon` | HTTP | No | ⚠️ BROKEN — `_first_match_re()` returns function, false negatives |

### Travel / Review

| Platform | ID | Method | Auth | Notes |
|---|---|---|---|---|
| TripAdvisor | `tripadvisor` | HTTP | No | ⚠️ BROKEN — `_first_match_re()` returns function, false negatives |
| Goodreads | `goodreads` | HTTP title | No | "username (N books) | Goodreads" | ✅ Working |

### Community / Forum

| Platform | ID | Method | Auth | Notes |
|---|---|---|---|---|
| Reddit | `reddit` | HTTP | No | See social section | ✅ Working |

### Infrastructure / Domain

| Platform | ID | Method | Auth | Notes |
|---|---|---|---|---|
| Domain | `domain` | DNS + HTTP + whois | No | Checks .com, .net, .org, .io, .co | ✅ Working |

## Tier 2 — Opt-in via `--platforms` (5 platforms)

JS-rendered or bot-protected platforms. Written and smoke-tested this session (September 2026). Default search now includes Tier 2 (see `searcher.py` — `_platforms_to_run()` defaults to `TIER1_PLATFORM_IDS | TIER2_PLATFORM_IDS`).

|| Platform | ID | Checker | Status ||
||---|---|---|---|---|
|| Twitter/X | `twitter` | `TwitterXChecker` | ✅ Works over HTTP (smoke-tested) ||
|| Instagram | `instagram` | `InstagramChecker` | ✅ Working (Playwright smoke-tested Sep 2026) — real profiles detected with full fields ||
|| TikTok | `tiktok` | Playwright JS render + visible-text detection | ✅ Working (detection logic fixed and verified Sep 2026 — see BUGS_AND_ROADMAP.md TikTok section) ||
|| LinkedIn | `linkedin` | `LinkedInChecker` | ⚠️ Limited by design (reCAPTCHA blocks headless) ||
|| Facebook | `facebook` | `FacebookChecker` | ⚠️ Unreliable — aggressive bot detection; real profiles often blocked/redirected ||

**Tier 2 fix history (this session):**
- `tier2.py` was missing `from playwright.async_api import async_playwright` — every Playwright-based checker (Instagram/TikTok/Facebook) crashed with `NameError`. Fixed.
- `searcher.py` default excluded Tier 2 — dashboard never checked these platforms. Fixed: default now includes Tier 2.
- Server restart required after `tier2.py` fix — Python caches imported modules in a running process. Static files (JS/CSS) don't need a restart.

To use Tier 2:
```bash
python -m fingerprint search elonmusk --platforms twitter instagram
```

Tier 2 platforms are now included in the default run (dashboard and bare `search` command) alongside Tier 1.

## Extending with New Checkers

### Step 1: Write the checker module

Create `fingerprint/checkers/yourplatform.py`:

```python
"""YourPlatform checker — detection method description."""

from __future__ import annotations

from fingerprint.checkers.base import AbstractBaseChecker, _first_match, _safe_int
from fingerprint.models import ProfileFields, SearchResult


class YourPlatformChecker(AbstractBaseChecker):
    platform_id = "yourplatform"
    platform_name = "Your Platform"

    async def check(self, identifier: str) -> SearchResult:
        url = f"https://yourplatform.com/{identifier}"
        resp = await self._client.get_raw(url, timeout=self._timeout)

        if resp.status_code == 404:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                profile_url=url,
            )

        # Real profile — extract fields
        title = _first_match(resp.text, r'<title>([^<]+)</title>')
        display_name = title or identifier

        avatar = _first_match(
            resp.text,
            r'<meta[^>]*og:image[^>]*content="([^"]+)"'
        )

        return SearchResult(
            platform_id=self.platform_id,
            platform_name=self.platform_name,
            exists=True,
            profile_url=url,
            profile=ProfileFields(
                display_name=display_name,
                username=identifier,
                avatar_url=avatar,
            ),
        )
```

**Important:** Use `_first_match()` (working) not `_first_match_re()` (broken). If you need regex extraction, use `_first_match(text, pattern)` — it wraps `re.search` correctly.

### Step 2: Register in `__init__.py`

Add to `fingerprint/checkers/__init__.py`:

```python
from fingerprint.checkers.yourplatform import YourPlatformChecker  # noqa: F401
register_checker(YourPlatformChecker.platform_id)(YourPlatformChecker)
```

Also add `"yourplatform"` to the `__all__` list.

### Step 3: Add to registry (if Tier 1)

Add the platform ID to `TIER1_PLATFORM_IDS` in `registry.py`. Also add a `Platform(...)` entry to the `PLATFORMS` list if it's not there already.

### Step 4: Test

```bash
python -m fingerprint search yourtestuser --platforms yourplatform
```

## Configuration

Via environment variables:

| Variable | Purpose | Default |
|---|---|---|
| `GITHUB_TOKEN` | GitHub API token (raises rate limit 60/hr → 5000/hr) | — |
| `FINGERPRINT_CONCURRENCY` | Parallel slot count | 15 |
| `FINGERPRINT_TIMEOUT` | Per-check timeout in seconds | 15 |

## Requirements

- Python 3.11+
- `httpx` — async HTTP client
- `dnspython` (`dns.resolver`) — DNS lookups for Bluesky PDS resolution
- `beautifulsoup4` — optional, for HTML parsing
- `whois` — optional, for domain checker whois data
- `playwright` — required for Tier 2 JS-rendered platforms

See `requirements.txt`.

## Known Limitations

### CRITICAL: `_first_match_re()` broken in base.py — FIXED

`fingerprint/checkers/base.py` had a broken `_first_match_re()` function with no return statement, and 72 call sites across 18 files passed only 1 arg instead of the required 2 (`text, pattern`). **Fixed September 2026** — return statement restored, all 72 call sites corrected. GitHub, GitLab, devto, twitch, and behave have local `_first_match_re` definitions that were corrupted by a prior regex pass (duplicate `text` parameter) — those were cleaned up too. `_first_match()` also updated to accept optional `flags` parameter (needed by Reddit checker).

**Before fix:** `python -m fingerprint search elonmusk` → ~8 hits / 27 platforms.  
**After fix:** → 19 hits / 27 platforms.

### GitLab checker `SearchResult` kwarg — FIXED

GitLabChecker passed `name=self.platform_name` to `SearchResult`, but the constructor expects `platform_name`. **Fixed** — changed to `platform_name=self.platform_name`.

### Reddit checker `_first_match()` arity — FIXED

RedditChecker called `_first_match(text, pattern, re.IGNORECASE)` but `_first_match` only took 2 args. **Fixed** — `_first_match()` in `base.py` now accepts an optional `flags` parameter.

### Web dashboard bugs (NOT YET FIXED)

**base.html line 61:** `<video autoplay ...>` tag is not closed — missing `</video>`. May cause rendering issues in some browsers.

**dashboard.html lines 94-97:** Example chips ("github", "twitter", "reddit") use `data-example` attribute, but `app.js` line 872 listens for `data-query`. Clicking example chips does nothing.

**app.js line 856:** Error handler references `currentSource` after it's been nulled on line 851. `currentSource.close()` and `currentSource = null` run first, then `currentSource` is referenced again.

### Dashboard startup (FIXED)

The `/` route previously threw `TypeError: unhashable type: 'dict'` because `TemplateResponse` was called without the required `request` argument. **Fixed** — `app.py` line 193 now passes `request` as first argument.

### Tier 2 not smoke-tested

Instagram, TikTok, Facebook checkers written but never tested against a real browser. TikTok detection logic has since been fixed and verified (BUGS_AND_ROADMAP.md TikTok section; 24 renders all correct). Instagram verified working. Facebook still unreliable due to aggressive bot detection. LinkedIn is fundamentally limited by reCAPTCHA (returns error for all headless requests). Twitter/X works over HTTP and is smoke-tested.

### Twitter/X Cloudflare false negatives

Cloudflare "Just a moment" pages cause false negatives. No Playwright fallback yet.

### discogs web: Cloudflare 403

Web endpoint returns 403 for both real and fake users. Removed from Tier 1. API endpoint works but wasn't wired as a checker.

### Remaining URL pattern bugs (not yet fixed)

- Blogger — 400 error, correct profile URL unknown
- GameJolt — generic page for both real/fake
- itch.io — generic page for both real/fake
- Something Awful — "Something happened" for both real/fake
- WordPress.com — vanity URLs don't resolve
- Mixcloud — identical response real/fake
- Strava — needs numeric ID resolution

### Platforms not in Tier 1

- **bandcamp** — has `Platform` entry but no HTTP checker. Removed from `TIER1_PLATFORM_IDS`.
- **discogs** — has `Platform` entry. Web endpoint blocked by Cloudflare. API endpoint works but not wired as a checker. Removed from `TIER1_PLATFORM_IDS`.

## Legal / Ethical

This tool queries **publicly available data only**. It does not hack, breach, or bypass authentication. It does not access private data. It does not store results beyond the current session.

- Respect platform rate limits
- Do not use for harassment, stalking, or doxxing
- This is a personal research tool. Not for redistribution or commercial use.
- Scraping public profiles is generally tolerated at low volume but technically against ToS of most platforms.


---

## Search types (updated)
- `username` (default) — searches all 43+ registered platforms in parallel.
- `email` — searches only `email` checker (Gravatar avatar lookup). Verified with real support emails. Click Email tab or use `--query-type email`.
- `phone` — searches only `phone` checker (E.164 skeleton). Click Phone tab or use `--query-type phone`.

---

## Feature status (current session)
- Dark/light mode toggle: `.dark` class with `localStorage` persistence; applied on load.
- Email/Phone tabs: enabled (`disabled` removed from HTML); tab click updates placeholder and sends `type=` in SSE URL.
