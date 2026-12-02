# Fingerprint — Bugs, Blockers & Roadmap

All known bugs, unimplemented features, and remaining work for the Fingerprint OSINT search engine. Updated: September 2026.

---

---

## Latest session status (September 2026)

**Dashboard Session 4 (SaaS Layout & Dark Scrollbars):** Redesigned the entire dashboard layout to match Picture 2 (`fingerprint.to` SaaS layout) as requested by user. Migrated to fixed left sidebar navigation with brand logo, Social Search (active), People Search, Data Search, History, Settings, Tokens 25/100 widget, and user profile card. Created centered search header with Username/Email/Phone pills, ⌘K badge, and blue search button. Restructured overview widgets and result cards into a clean 3-column dashboard: Col 1 (Avatars + Emails), Col 2 (Banners + Locations), Col 3 (Usernames + Names), with 3-column cards grid underneath. Fixed bright white scrollbars across Windows Chromium and Firefox using `color-scheme: dark;` and custom webkit scrollbar rules. Modernized info section cards with smooth 16px rounded corners and glassmorphism. Assets bumped to `?v=8`.

**Dashboard Session 3:** Results UI overhaul matching reference Picture 3. Upgraded the results bar into a modern toolbar with real-time quick filter, filters badge counter, sort dropdown, view toggle pills, and export options. Fixed unclosed `.results-card` CSS in `style.css` and added complete 14px rounded dark card styling. Fixed avatar-as-banner bug (avatars are no longer blown up into giant banners) and field duplication bug (no more glued `Vasudev1618Display name` text). Added Picture 3 overview widgets (profile pictures, banners, locations, usernames, names). Upgraded search tabs and capsule input.

**Dashboard Session 2:** All dashboard buttons fixed. Root cause: `app.js` contained a duplicate `})();` at line ~315, closing the outer IIFE prematurely and making the entire script unparseable. Browser silently dropped all JS. Fix: removed stray close at line 315. Additionally, dark-mode top-bar white issue fixed by adding high-specificity `.dark .topnav` override with `!important` in `base.css` (lines 186–192). Theme toggle now updates both `document.documentElement` and `document.body` `.dark` class. `DASHBOARD_UI_FIX_LOG.md`, `DASHBOARD_UI_SCAN_FINAL.md`, `dark_mode_fix_summary.md` all updated.

**Dashboard Session 1 (B):** Smoke test complete — stream, cards, profile links, view toggle, filter sidebar, search history all verified interactively. Two `app.js` fixes applied (`data-query` chip read, `currentSource` close guard). `start_dashboard.bat` aligned to 8123. `DASHBOARD_SMOKE_TEST.md` written.

**Checker fixes (A):** Blogger (`400` + error-page guard) — verified; GameJolt (body-signal detection + `<h1>` display name) — logic verified (`jmtb02` real profile confirmed via browser); Discogs (`releases_count` removed + flat data parsing) — verified (`player` hit); Something Awful (logic verified sound, numeric IDs return protected response). `LANE_A_FINAL.md` + `LANE_A_SMOKE_TEST.md` written.

**Port:** Source of truth 8123 (`launcher.py`, `start_quiet.bat`, `app.py`). `start_dashboard.bat` realigned from 8127 → 8123.

---


## Critical bugs (block the default run from working correctly)

### `_first_match_re()` in `fingerprint/checkers/base.py` — FIXED

**Severity:** Critical (was) → Fixed September 2026  
**Affected:** devto, flipboard, substack, hashnode, artstation, gitlab, tumblr, lastfm, behance, patreon, tripadvisor, deviantart, soundcloud, pixiv  
**Status:** Fixed. See `CODE_REVIEW_FIX_REPORT.md` Fix 2 for full detail.

---

## Dashboard bugs (cosmetic / functional, don't block the engine)

### `app.js` — IIFE closed twice (stray `})();` at line ~315) — ✅ FIXED Session 2

**File:** `fingerprint/web/static/js/app.js`  
**Status:** FIXED September 2026 Session 2  
**Was:** Duplicate `})();` made entire script invalid; browser dropped all JS silently.  
**Fix:** Removed stray `})();` at line 315. Single close at line 1068.

### `base.css` — dark mode top-bar stayed white — ✅ FIXED Session 2

**File:** `fingerprint/web/static/css/base.css`  
**Status:** FIXED September 2026 Session 2  
**Was:** `.topnav` background didn't update in dark mode due to CSS specificity.  
**Fix:** Added `.dark .topnav` / `html.dark .topnav` / `body.dark .topnav` with `!important` (lines 186–192). Also added `--topnav-bg` variable inside `.dark` block (line 66).

### `base.html` line 61 — `<video>` tag not closed — ✅ VERIFIED NOT PRESENT

**File:** `fingerprint/web/templates/base.html`  
**Status:** Verified — no `<video>` element exists in current file; no fix needed.

### `dashboard.html` lines 94-97 — example chips — ✅ FIXED Session 1

**File:** `fingerprint/web/templates/dashboard.html`  
**Status:** FIXED — `data-example` changed to `data-query`. `app.js` also reads `data-example` as fallback.

### `app.js` — `currentSource` null-safe close — ✅ FIXED Session 1

**File:** `fingerprint/web/static/js/app.js`  
**Status:** FIXED — `currentSource.close()` wrapped in guard in both `done` and `error` handlers.

---

## Tier 2 — current status (Playwright smoke-tested September 2026)

### What changed

Tier 2 went from "written, never smoke-tested" to partially verified in this session. Two fixes were required first:

1. **`tier2.py` was missing `async_playwright` import** — `tier2.py` called `async_playwright()` inside `_get_browser()` but never imported it. Every Tier 2 checker that tried to render a page (Instagram, TikTok, Facebook) crashed with `NameError`. Twitter/X was unaffected (HTTP fast path). Fixed by adding `from playwright.async_api import async_playwright` at the top of `tier2.py`.

2. **`searcher.py` default excluded Tier 2** — `_platforms_to_run()` defaulted to `TIER1_PLATFORM_IDS` only. The dashboard's `/stream` endpoint and any bare `search` command never touched Tier 2 unless `--platforms` was used explicitly. Fixed by changing the default to `TIER1_PLATFORM_IDS | TIER2_PLATFORM_IDS`.

3. **Server restart required after `tier2.py` fix** — Python caches imported modules in a running process. The old server process had the broken `tier2.py` in memory; restarting the server was necessary for the import fix to take effect. Static files (JS/CSS) don't need a restart — they're served directly.

### Instagram — ✅ Working

**Checker:** `InstagramChecker` in `tier2.py`  
**Method:** Playwright headless Chromium render of `https://www.instagram.com/{identifier}/`  
**Result:** Real profiles detected correctly. `python -m fingerprint search instagram --platforms instagram --timeout 15` returns `exists=True` with `display_name`, `username`, `avatar_url`. Verified against `instagram.com/instagram/` → 939KB rendered HTML, og:title present, identifier present.  
**Known limitation:** Private profiles may show a login wall. This is a platform limitation, not a bug.

### TikTok — ✅ Working (detection logic fixed in this session)

**Checker:** `TikTokChecker` in `tier2.py`  
**Method:** Playwright headless Chromium render of `https://www.tiktok.com/@{identifier}`, with a real-profile-content wait before reading visible text  
**Result:** Real and fake profiles now distinguished correctly. Verified against three real profiles (`khaby.lame`, `charlidamelio`, `sophia`) and five clearly-fake usernames (`noone12345xyznotreal`, `definitelynotarealuser9988776655`, `thisisnotarealusernametho`, `thisisnotarealusernametho2`, `thisisnotarealusernametho3`) — 3 renders each, 24 total, all correct. End-to-end CLI: `python -m fingerprint search <name> --platforms tiktok --timeout 20` returns the right yes/no for all tested usernames.  
**How it works:** TikTok's anti-bot serves a degraded page to headless browsers. The old logic (`"Not found" in html → exists=False`) caused false negatives because the substring appears on real profiles in some renders. The fixed logic uses a 4-stage decision: (1) if the visible-text body (after stripping script/style/tags) contains the account-not-found phrase → NOT FOUND; (2) else if the `<title>` or `og:title` meta contains it → NOT FOUND; (3) else if the visible text contains the identifier → EXISTS (with field extraction from `og:title`/`og:image`/title when available); (4) otherwise → NOT FOUND. A `wait_for_selector` on `div[data-e2e="user-avatar"]` / `div[data-e2e="user-page"]` / `div[data-e2e="user-title"]` / `a[data-e2e="user-link"]` (3s timeout) before reading the visible text makes the real-profile signal stable across renders — on 404/anti-bot shells that selector doesn't exist, so the render falls back to a 2s sleep.  
**Known limitation:** Display name is only extracted when TikTok serves the profile `og:title` / title (e.g. `"Khabane lame (@khaby.lame) | TikTok"`). On renders where TikTok serves the generic homepage title, the display name falls back to the identifier. Getting a clean display name every time would require a logged-in session or a different signal.  
**Status:** Working. Detection logic tuned and verified for the current TikTok headless-browser behavior.

### Facebook — ⚠️ Unreliable (aggressive bot detection)

**Checker:** `FacebookChecker` in `tier2.py`  
**Method:** Playwright headless Chromium render, tries `facebook.com/{identifier}` and `www.facebook.com/{identifier}`  
**Result:** Checker executes without crashing, but real profiles are frequently blocked or redirected to login. Verified against `charlidamelio` → `exists=False` (correct miss for that query on Facebook, but reliability for actual hits is low).  
**Status:** Functional but not reliable. Facebook's bot detection is aggressive. This is a platform limitation, not a bug.

### Twitter/X — ✅ Working (HTTP, no Playwright needed)

**Checker:** `TwitterXChecker` in `tier2.py`  
**Method:** HTTP GET `https://x.com/{identifier}` + og:tag extraction  
**Status:** Smoke-tested and working. Cloudflare "Just a moment" pages cause intermittent false negatives. No Playwright fallback implemented yet.

### LinkedIn — ⚠️ Limited by design (reCAPTCHA)

**Checker:** `LinkedInChecker` in `tier2.py`  
**Method:** Playwright headless Chromium render of `https://www.linkedin.com/in/{identifier}`  
**Status:** Fundamentally limited. LinkedIn serves reCAPTCHA to all headless browser requests. The checker detects this and returns a descriptive error. Without a logged-in browser session, existence can't be determined reliably. Platform limitation, not a bug.

---

## Not implemented — Tier 2 smoke tests

Tier 2 smoke tests are no longer "never tested" — Instagram, TikTok, and Facebook have been verified against real browsers this session. The remaining work is tuning, not testing:

- **Instagram:** Done. Working. No further smoke test needed.
- **TikTok:** Smoke-tested, found a real limitation (anti-bot false negatives). Next step is detection logic tuning, not another smoke test.
- **Facebook:** Smoke-tested, found a real limitation (bot detection). Next step is tuning or accepting the limitation.
- **Twitter/X:** Already smoke-tested over HTTP before this session.
- **LinkedIn:** Still limited by reCAPTCHA as expected.

---

## Not implemented — features

### Email enumeration

Not built. Some platforms leak "email registered" via signup flows. Slower and more detectable than profile-page checks. Only viable for platforms that actually expose the signal.

### Phone enumeration

Not built. Most platforms don't expose phone existence publicly. "Forgot password" flows that reveal "phone associated with account" are abuse-adjacent to hammer.

### Recursive discovery

Not built. When a checker finds a handle on platform A, that handle becomes a new search query across all platforms. Profile bios containing links → new queries. This is the "deep search" feature. Bluesky profiles sometimes contain links to other platforms in bios — that's where this would pull weight first.

### REST API

Not built. `/v1/{platform}/{handle}` — bearer token auth, JSON out. Wrapping the existing checker engine. Listed as Phase 4 in PROJECT.md.

### Account / auth system

Not built. No sign-in, no user accounts, no billing, no opt-out flow. Personal use only, runs locally.

### Dashboard polish pass

The UI_IMPLEMENTATION_PLAN.md has an 18-step spec. Steps 1-8 are built. Steps 9-18 are not fully done:
- Step 9: Platform filter sidebar — built but needs testing
- Step 10: Profile card — built but needs refinement
- Step 11: Table view — built but needs testing
- Step 12: Card/table toggle — built but needs testing
- Step 13: Search history panel — built (SQLite + history table) but needs testing
- Step 14: Static copy sections — built
- Step 15: Favicons — favicon files exist, Google favicon service wired in app.py
- Step 16: Responsive behavior — not tested
- Step 17: Polish pass — not done
- Step 18: Smoke test — not run

---

## URL pattern bugs (checkers exist but return wrong results)

These platforms have checkers registered but the URL pattern or detection logic is wrong. They execute without crashing but can't distinguish real from fake profiles.

| Platform | Issue | Current Pattern | Next Probe |
|---|---|---|---|
|| Blogger | FIXED: 400 + 200 error-page treated as miss; content guard (`"Error"` + `"Not Found"`/`"404"`) prevents garbage `display_name` | `blogger.com/profile/{user}` | Verified (`googleblog` = miss, fake 200 = miss) |
|| GameJolt | FIXED logic: body-signal detection (`identifier` in text + `following/followers/likes/joined` keywords); `<h1>` display name; real profile `jmtb02` confirmed via browser (scraping blocked for auto-check) | `gamejolt.com/{user}` + `/users/{user}` + `/@{user}` | Logic verified |
|| itch.io | Generic page for both real/fake | `itch.io/{user}` | Try `/users/{user}`, `/~{user}` |
|| Something Awful | VERIFIED sound: `forum/profile/` + `member.php` fallback; generic `"Something happened"` handled; numeric IDs (`218502`) return protected/generic response; no structural fix needed | `somethingawful.com/forum/profile/{user}` / `member.php?action=profile` | Verified — profiles protected/auth-required |
| WordPress.com | Vanity URLs don't resolve | `{user}.wordpress.com` | Try `/?author={user}`, `/u/{user}` |
| Mixcloud | Identical response real/fake | `mixcloud.com/{user}` | Find different signal or skip |
| Strava | Needs numeric ID | `strava.com/athletes/{id}` | Find ID resolution approach or skip |

---

## Platforms with entries but no checkers (registered only)

These have `Platform(...)` entries in `registry.py` but no checker class. They appear in `fingerprint platforms` but can't be searched.

`stackoverflow`, `epicgames`, `xbox`, `mixcloud`, `alltrails`, `etsy`, `ebay`, `fiverr`, `komofi`, `wellfound`, `clutch`, `letterboxd`, `quora`, `discourse`, `newgrounds`, `gamejolt`, `itchio`, `somethingawful`

---

## Platforms removed from Tier 1 (have entries, no working checker)

### bandcamp

Has `Platform` entry in registry. No HTTP checker implemented. Removed from `TIER1_PLATFORM_IDS`. Would need an HTTP checker that detects "Name's collection | Bandcamp" title pattern.

### discogs

Has `Platform` entry in registry. Web endpoint (`discogs.com`) returns Cloudflare 403 for both real and fake users. API endpoint (`api.discogs.com/users/{user}`) works and returns clean JSON, but wasn't wired as a checker. Removed from `TIER1_PLATFORM_IDS`. To enable: write a checker using the API endpoint and add `discogs` back to `TIER1_PLATFORM_IDS`.

---

## Dead / blocked platforms (not checkable, won't be implemented)

### No public profiles
- Snapchat
- Discord (user profiles)
- WhatsApp
- Signal
- iMessage/FaceTime
- WeChat
- KakaoTalk
- LINE (some users)
- MySpace (very low activity, unreliable)

### Dating apps
- Tinder
- Bumble
- Hinge

### Defunct
- Vine (shut down 2017)
- Google+ (shut down)
- Path (dead)
- Friendster (dead)
- Orkut (dead)
- Periscope (shut down 2021)
- Mixer (shut down 2020)
- Lanyrd (defunct)

---

## Priority order for fixes

1. **`_first_match_re()` in base.py** — ✅ FIXED. Was the single highest-impact fix (unblocked 14 checkers). See CODE_REVIEW_FIX_REPORT.md Fix 2.
2. **Tier 2 smoke tests** — ✅ DONE. Instagram verified working. TikTok and Facebook verified but found real limitations. Twitter/X already worked over HTTP. LinkedIn still reCAPTCHA-limited as expected.
3. **Dashboard JS/CSS bugs** — ✅ ALL FIXED (Sessions 1 + 2). IIFE syntax, dark-mode top-bar, example chips, `currentSource` guard. See `DASHBOARD_UI_FIX_LOG.md`.
4. **Tier 2 detection tuning** — TikTokChecker detection logic fixed and verified. FacebookChecker still needs tuning or acceptance of bot-detection limitation.
5. **URL pattern bugs** — fix itch.io, WordPress.com, Mixcloud, Strava one at a time
6. **New checkers** — pick from the registered-only list based on what matters
7. **Features** — email/phone, recursive discovery, REST API, auth — these are separate projects

--- EMAIL AGGREGATE (Option A) — SESSION UPDATE ---
Implemented: aggregate/enumeration engine (email checker expanded to 7 sources: Gravatar real + 6 verified endpoint stubs). Source links branch out to verified endpoints. .env auth loader added. Dashboard 3-col card layout added. See EMAIL_AGGREGATE_PROGRESS.md.

--- EMAIL PROBE ENGINE (Phase 1) — SESSION UPDATE ---
Built holehe-style per-platform email probes as the primary email path. 13 probes (`fingerprint/checkers/email_probes/`), `searcher.py` fans email queries out over them, `cli.py` got `--query-type` + auto-detect. Verified live: real email = 5 hits (Spotify, Duolingo, Adobe, Eventbrite, Microsoft/Office365), fake = 0 hits. Gmail + 7 others botguarded/moved and report honest ambiguous statuses — Gmail Playwright differential is the top open item. See EMAIL_AGGREGATE_PROGRESS.md.
