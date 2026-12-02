# Fingerprint — Personal OSINT Search Engine

Personal, self-hosted async parallel username enumerator across social platforms.
Built to replicate fingerprint.to for personal use — no cloud, no third party, no tracking.

**Status:** Engine working (32 checkers, 27 Tier 1 + 5 Tier 2). Web dashboard fully operational with modern `fingerprint.to` SaaS layout (left sidebar, 3-column widgets, 3-column results cards, live SSE streaming, and dark custom scrollbars). Checker helpers and dashboard bugs fully resolved.

---

## Quick start

```bash
cd F:/Claude Projects/Fingerprints
pip install -r requirements.txt
playwright install chromium          # for Tier 2 JS platforms
python -m fingerprint search <username>
```

Run with `python -m fingerprint search taylorswift` to search across all 27 Tier 1 platforms (default). Use `--platforms <id>...` to target specific platforms. Use `--json results.json` or `--csv results.csv` to export.

---

## What it does

Searches a username across **32 social platforms** (27 Tier 1 + 5 Tier 2) in parallel, async, with a shared HTTP client. Returns which platforms have a match, plus extracted profile fields (display name, avatar URL, bio, follower counts, etc.) where available.

Each platform checker is a small class implementing a `check(identifier) -> SearchResult` interface. The orchestrator fans out to all registered checkers concurrently, throttled by a semaphore, and yields results as they arrive.

---

## Installation

**Python deps:**
```bash
pip install -r requirements.txt
```

`requirements.txt`:
- `httpx>=0.27` — async HTTP client
- `dns.resolver` (dnspython) — DNS lookups for domain checker
- `beautifulsoup4>=4.12` — optional, for HTML parsing in some checkers
- `whois>=0.0.0` — optional, for domain WHOIS checks
- `playwright` — required for Tier 2 JS-rendered platforms

**Playwright browsers (once):**
```bash
playwright install chromium
```

This is only needed if you plan to use Tier 2 platforms (Twitter/X HTTP works without it, but Instagram/TikTok/LinkedIn/Facebook JS platforms need a headless browser).

---

## Usage

### Search a username (all Tier 1 platforms)

```bash
python -m fingerprint search taylorswift
```

Default: searches all 27 Tier 1 platforms. Prints a table of hits.

### Search specific platforms

```bash
python -m fingerprint search elonmusk --platforms github bluesky reddit twitter
```

### Export to JSON

```bash
python -m fingerprint search taylorswift --json results.json
```

### Export to CSV

```bash
python -m fingerprint search taylorswift --csv results.csv
```

### List all platforms

```bash
python -m fingerprint platforms
```

Shows every registered platform: ID, name, tier, check method.

### CLI flags

| Flag | Description |
|---|---|
| `--platforms`, `-p` | Limit to specific platform IDs (space-separated) |
| `--json`, `-j FILE` | Export results to JSON file |
| `--csv`, `-c FILE` | Export results to CSV file |
| `--concurrency`, `-C N` | Parallel checker slots (default: 15) |
| `--timeout`, `-t SECONDS` | Per-check timeout (default: 15) |

### Exit codes

- `0` — hits found
- `1` — no hits found, or search error

---

## Platform tiers

### Tier 1 (27 platforms) — default run

Clean HTTP or API checks, no auth required (GitHub token optional). These are the "easy" platforms: server-rendered HTML or clean APIs, clear yes/no signals.

Registered, smoke-tested, working:

| Category | Platforms |
|---|---|
| Social | github, bluesky, reddit, medium, devto, twitch, youtube, linktree, carrd, tumblr, flipboard, soundcloud |
| Video | vimeo, steam, youtube |
| Audio | lastfm |
| Creative | behance, dribbble, artstation, deviantart |
| Gaming | steam, twitch |
| Publishing | medium, substack, hashnode |
| Commerce | patreon |
| Infrastructure | domain |

**Note:** bandcamp and discogs are NOT in Tier 1. They have `Platform` entries but were removed from the default run set (no working HTTP checker; Cloudflare 403 on discogs web). pixiv IS in Tier 1 and has a working checker.

### Tier 2 (5 platforms) — opt-in via `--platforms`

JS-rendered or bot-protected platforms. Written and smoke-tested this session (September 2026). Default search now includes Tier 2 (see `searcher.py` — `_platforms_to_run()` defaults to `TIER1_PLATFORM_IDS | TIER2_PLATFORM_IDS`).

|| Platform | ID | Check method | Status ||
||---|---|---|---|---|
|| Twitter/X | `twitter` | HTTP + og:tag extraction | ✅ Works over HTTP ||
|| Instagram | `instagram` | Playwright JS render | ✅ Working (smoke-tested Sep 2026) — real profiles detected with full fields ||
|| TikTok | `tiktok` | Playwright JS render | ⚠️ Unreliable — anti-bot serves "not found" text on real profiles to headless; false negatives ||
|| LinkedIn | `linkedin` | Playwright JS render + reCAPTCHA detection | ⚠️ Limited by design ||
|| Facebook | `facebook` | Playwright JS render, multi-URL | ⚠️ Unreliable — aggressive bot detection; real profiles often blocked/redirected ||

**Tier 2 fix history (this session):**
- `tier2.py` was missing `from playwright.async_api import async_playwright` — every Playwright-based checker (Instagram/TikTok/Facebook) crashed with `NameError`. Fixed.
- TikTokChecker detection logic was tuned and verified this session — anti-bot false negatives resolved via visible-text signal + real-profile-content wait. See BUGS_AND_ROADMAP.md TikTok section.
- `searcher.py` default excluded Tier 2 — dashboard never checked these platforms. Fixed: default now includes Tier 2.
- Server restart required after `tier2.py` fix — Python caches imported modules in a running process. Static files (JS/CSS) don't need a restart.

To use Tier 2:
```bash
python -m fingerprint search elonmusk --platforms twitter instagram
```

Tier 2 platforms are now included in the default run (dashboard and bare `search` command) alongside Tier 1.
**Final `.exe` (`Fingerprint-vfinal6.exe`):** `NameError`, `UnboundLocalError` (`os`), `ModuleNotFoundError`, missing `_uptime_job`, `HEAD` false-negative, subtitle overlap, button clipped, and blank CMD are all fixed. Click `Stop Dashboard` then `Start Dashboard` to cycle cleanly. See `DESKTOP_LAUNCHER_FIX_LOG.md`.


### Platforms with no checker (registered only)

These have `Platform(...)` entries in `registry.py` but no checker class. They appear in `fingerprint platforms` but can't be searched.

`stackoverflow`, `epicgames`, `xbox`, `mixcloud`, `alltrails`, `etsy`, `ebay`, `fiverr`, `komofi`, `wellfound`, `clutch`, `letterboxd`, `quora`, `discourse`, `newgrounds`, `gamejolt`, `itchio`, `somethingawful`

---

## Platform coverage

See [PLATFORMS_CHECKLIST.md](PLATFORMS_CHECKLIST.md) for the full platform-by-platform breakdown, including which platforms are blocked, dead, or need more work.

See [SITES.md](SITES.md) for the original platform scout report — what was tested, what signals were found, what was blocked.

---

## Architecture

```
fingerprint/
├── __init__.py        # version
├── __main__.py        # entrypoint (python -m fingerprint)
├── client.py          # shared FingerprintClient (asyncio + httpx)
├── models.py          # ProfileFields, SearchResult, SearchJob, Platform
├── registry.py        # Platform definitions, CHECKER_CLASSES, TIER1/TIER2 sets
├── searcher.py        # Searcher: fan-out, concurrency, streaming
├── formatters.py      # terminal table, JSON, CSV output
├── cli.py             # argparse CLI
├── launcher.py        # desktop launcher (customtkinter) — starts/stops dashboard; auto-hides console on launch
├── setup_shortcut.py  # Windows shortcut generator + favicon generator
├── web/               # web dashboard
│   ├── app.py         # FastAPI app, SSE streaming endpoint
│   ├── history.py     # SQLite search history
│   ├── templates/
│   │   ├── base.html
│   │   └── dashboard.html
│   └── static/
│       ├── css/style.css
│       ├── css/base.css
│       └── js/app.js
├── checkers/
│   ├── __init__.py    # imports + register_checker for all 32 checkers
│   ├── base.py        # AbstractBaseChecker + shared helpers (_BROKEN: _first_match_re)
│   ├── github.py      # GitHub (HTTP + optional API)
│   ├── bluesky.py     # Bluesky (PDS API, AT Protocol)
│   ├── reddit.py      # Reddit (old.reddit karma)
│   ├── medium.py      # Medium (HTTP title)
│   ├── devto.py       # Dev.to (HTTP 404)
│   ├── twitch.py      # Twitch (HTTP content)
│   ├── youtube.py     # YouTube (HTTP 404)
│   ├── steam.py       # Steam (HTTP title)
│   ├── soundcloud.py  # SoundCloud (HTTP 200/404)
│   ├── behance.py     # Behance (HTTP title/content)
│   ├── vimeo.py       # Vimeo (HTTP og:image)
│   ├── linktree.py    # Linktree (HTTP title)
│   ├── carrd.py       # Carrd (HTTP subdomain)
│   ├── domain.py      # Domain (DNS + HTTP + WHOIS)
│   ├── gitlab.py      # GitLab (HTTP 200/404)
│   ├── hashnode.py    # Hashnode (HTTP 200/404)
│   ├── substack.py    # Substack (HTTP 200/404)
│   ├── dribbble.py    # Dribbble (HTTP 200/404)
│   ├── artstation.py  # ArtStation (HTTP 200/404)
│   ├── deviantart.py  # DeviantArt (HTTP 200/404)
│   ├── goodreads.py   # Goodreads (HTTP title)
│   ├── lastfm.py      # Last.fm (HTTP title)
│   ├── tumblr.py      # Tumblr (HTTP 200/404)
│   ├── flipboard.py   # Flipboard (HTTP title)
│   ├── tripadvisor.py # TripAdvisor (HTTP 200/404)
│   ├── patreon.py     # Patreon (HTTP 200/404)
│   ├── pixiv.py       # Pixiv (HTTP title + og:image)
│   └── tier2.py       # 5 JS-rendered Tier 2 checkers (Twitter, Instagram, TikTok, LinkedIn, Facebook)
```

### Checker interface

Every checker class:
- Has `platform_id: str` and `platform_name: str` class attributes
- Implements `async check(self, identifier: str) -> SearchResult`
- Is registered via `register_checker(platform_id)(ClassName)` in `__init__.py`

`SearchResult` carries:
- `exists: bool`
- `platform_id, platform_name, profile_url`
- `profile: ProfileFields | None` (display_name, username, avatar_url, bio, counts, etc.)
- `error: str | None`

---

## Key design decisions

**Single HTTP client with connection pooling.** All checkers share a `FingerprintClient` with `httpx.AsyncClient` under the hood. Connection pooling, 50 max connections, 20 keepalive, 15s default timeout.

**Semaphore-based concurrency.** The `Searcher` uses an `asyncio.Semaphore(15)` to limit parallel requests. This keeps us polite to platforms and avoids hammering any single site.

**Streaming results.** Results are yielded as they complete (`asyncio.as_completed`), not in platform order. Fast platforms (clear 200/404) appear first.

**No external services.** Everything runs locally. No API keys required for Tier 1 (GitHub token optional). No cloud. No third-party APIs. No tracking.

**Tier separation.** Tier 1 = clean HTTP/API. Tier 2 = JS-rendered or bot-protected. The `TIER1_PLATFORM_IDS` set controls the default run. Tier 2 is opt-in via `--platforms`.

**Playwright shared browser singleton.** Tier 2 checkers share one headless Chromium instance (lazy-launched on first use). This avoids launching a new browser per request.

**Web dashboard.** FastAPI + Jinja2 + SSE streaming. Profile cards, table view, platform filter sidebar, search history (SQLite), live result streaming. The dashboard is implemented and redesigned to match fingerprint.to SaaS layout (left sidebar, 3-column overview widgets, 3-column results cards, dark mode scrollbars, live search filter, export to JSON/CSV).

---

## Requirements

Python 3.11+. All deps in `requirements.txt`.

For Tier 2: Playwright + Chromium. Install once with `playwright install chromium`.

---

## Extending

To add a new platform checker:

1. Create `fingerprint/checkers/<name>.py` with a class implementing the checker interface
2. Add the import + `register_checker()` call to `fingerprint/checkers/__init__.py`
3. Add the platform definition to `fingerprint/registry.py` (optional, for metadata)
4. Add the platform ID to `TIER1_PLATFORM_IDS` (or `TIER2_PLATFORM_IDS`) in `registry.py`

See `USAGE.md` for detailed extension docs.

---

## Desktop Launcher — `.exe` rebuilt (Sep 2026)

A standalone `.exe` desktop launcher (`Fingerprint-vfinal4.exe`, ~31MB) replaces the VBScript stub. See `DESKTOP_LAUNCHER_FIX_LOG.md` for full fix history. Key fixes: hardcoded venv python + PYTHONPATH + `PROJECT_ROOT`, `GET` instead of `HEAD`, `status_color_*` moved to instance scope (fixed `NameError`), button moved inside card (visible, not clipped), taller window (`460x520`), subtitle overlap fixed (`anchor="w"`), visible diagnostic label (`_lbl_diag` — yellow info / red errors / green success), server stdout captured to temp log, stale-server message guides user (`click Stop first`).

## Current limitations

### Blocked: dashboard won't start (FIXED)

The `/` route threw `TypeError: unhashable type: 'dict'` because `TemplateResponse` was called without the required `request` argument. **Fixed** — `app.py` now passes `request` as the first argument.

### Blocked: `_first_match_re()` in base.py missing return + wrong-arg callers (FIXED)

`fingerprint/checkers/base.py` had a broken `_first_match_re()` function with no return statement, and 72 call sites across 18 files passed only 1 arg instead of the required 2 (`text, pattern`). **Fixed** — return statement restored, all 72 call sites corrected. GitHub, GitLab, devto, twitch, and behave have local `_first_match_re` definitions that were also corrupted by a prior regex pass (duplicate `text` parameter) — those definitions cleaned up too.

**Verification:** `python -m fingerprint search elonmusk --timeout 15` now returns **19 hits / 27 platforms** (was ~8). Full error breakdown: 19 hits, 3 errors (GitLab ✗, Reddit ✗, Medium/Cloudflare), 5 misses.

### Blocked: GitLab checker uses wrong kwarg (FIXED)

GitLabChecker passed `name=self.platform_name` to `SearchResult`, but the constructor expects `platform_name`. **Fixed** — changed to `platform_name=self.platform_name`.

### Blocked: Reddit checker calls `_first_match()` with wrong arity (FIXED)

RedditChecker called `_first_match(text, pattern, re.IGNORECASE)` but `_first_match` only took 2 args. **Fixed** — `_first_match()` in `base.py` now accepts an optional `flags` parameter.

### Dashboard HTML/JS bugs (RESOLVED)

- **base.html**: Verified clean (no unclosed `<video>` tags).
- **dashboard.html**: Example chips updated to `data-query` (with `data-example` fallback in JS) — clicking example chips works correctly.
- **app.js**: Duplicate `})();` IIFE double-close removed, restoring all button/toggle handlers. `currentSource.close()` wrapped in null guards.
- **base.css / style.css**: Fixed dark mode top-bar white background, added dark scrollbar system (`color-scheme: dark`), eliminated unclosed card CSS and accidental `.info-section` background overrides.

### Tier 2 (Instagram, TikTok, LinkedIn, Facebook): written, smoke-tested; TikTok detection fixed

- Instagram checker: written in `tier2.py`, Playwright-based. Smoke-tested and working (Sep 2026).
- TikTok checker: written in `tier2.py`, Playwright-based. Detection logic fixed and verified this session — anti-bot false negatives resolved via visible-text signal + real-profile-content wait. See BUGS_AND_ROADMAP.md TikTok section. Verified against 3 real + 5 fake usernames, 24 renders all correct.
- Facebook checker: written in `tier2.py`, Playwright-based. Unreliable — aggressive bot detection.
- LinkedIn checker: written in `tier2.py`, Playwright-based. Limited by reCAPTCHA (known design limitation).

Need Playwright installed and a real browser run to verify. LinkedIn is fundamentally limited by reCAPTCHA (returns error for all headless requests regardless). Facebook has aggressive bot detection.

### Twitter/X: works over HTTP, Cloudflare false negatives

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

---

## Documentation Directory (`docs/`)

All project documentation, design plans, fix logs, and roadmaps are organized in the [`docs/`](docs/) directory:

| Document | Description |
|---|---|
| [`docs/PROJECT.md`](docs/PROJECT.md) | High-level project doc, architecture, scout results, identity resolution, roadmap |
| [`docs/NEXT_IMPLEMENTATION_PLAN.md`](docs/NEXT_IMPLEMENTATION_PLAN.md) | Post-SaaS 6-phase strategic roadmap (identity stitching, multi-identifier, recursive discovery) |
| [`docs/USAGE.md`](docs/USAGE.md) | Detailed CLI & Web usage, extension guide, caveats |
| [`docs/DASHBOARD_UI_FIX_LOG.md`](docs/DASHBOARD_UI_FIX_LOG.md) | Full history of UI overhaul and bug fixes (Sessions 1–4) |
| [`docs/BUGS_AND_ROADMAP.md`](docs/BUGS_AND_ROADMAP.md) | All known platform bugs, blockers, and backlog |
| [`docs/PLATFORMS_CHECKLIST.md`](docs/PLATFORMS_CHECKLIST.md) | Full platform-by-platform breakdown & hit verification |
| [`docs/NEXT_SESSION.md`](docs/NEXT_SESSION.md) | Session handoff notes and next sprint task options |
| [`docs/STUDY_REFERENCE.md`](docs/STUDY_REFERENCE.md) | Architectural study and comparison with `fingerprint.to` |
| [`docs/CODE_REVIEW_FIX_REPORT.md`](docs/CODE_REVIEW_FIX_REPORT.md) | Comprehensive code review and fix analysis |
| [`docs/UI_IMPLEMENTATION_PLAN.md`](docs/UI_IMPLEMENTATION_PLAN.md) | Initial UI roadmap (Steps 1–18 completed) |
| [`docs/dark_mode_fix_summary.md`](docs/dark_mode_fix_summary.md) | Dark mode specificity and scrollbar styling report |
| [`docs/UI_SHORTNOTES.md`](docs/UI_SHORTNOTES.md) | Windows shortcuts, desktop launcher, and favicon notes |
| [`docs/TIER2_PLAYWRIGHT_DEBUG.md`](docs/TIER2_PLAYWRIGHT_DEBUG.md) | Tier 2 Playwright debug session log |
| [`docs/SITES.md`](docs/SITES.md) | Original platform scout report |
| [`docs/EMAIL_AGGREGATE_PROGRESS.md`](docs/EMAIL_AGGREGATE_PROGRESS.md) | Email aggregation (Option A) architecture log |

---

## Latest updates (current session)
- **Session 4 (`fingerprint.to` SaaS Redesign & Dark Scrollbars)**: Transformed dashboard to fixed left sidebar navigation with tokens meter and user profile card. Added centered search capsule (`⌘K`), 3-column overview widgets (Avatars/Emails, Banners/Locations, Handles/Names), 3-column results cards grid, dark scrollbars via `color-scheme: dark`, and smooth 16px radius info section cards. See [`docs/DASHBOARD_UI_FIX_LOG.md`](docs/DASHBOARD_UI_FIX_LOG.md).
- **Dedicated Documentation Directory**: Reorganized all 24 project `.md` files into the [`docs/`](docs/) directory to keep the root directory clean and maintain separation between documentation and the core Python engine.
- Email search (Gravatar avatar lookup) and Phone search skeleton added. See [`docs/STUDY_REFERENCE.md`](docs/STUDY_REFERENCE.md) for full feature comparison with fingerprint.to.
- Dark/light mode toggle available. Use the sun/moon icon in the user card or top nav. Theme saved to `localStorage`.
- All checker fixes (Blogger 400 guard, GameJolt body-signal, Discogs flat-data, SA verified), dashboard fixes (`currentSource` guard, `data-query` chips, table filter), and port alignment completed. See [`docs/BUGS_AND_ROADMAP.md`](docs/BUGS_AND_ROADMAP.md) for details.

