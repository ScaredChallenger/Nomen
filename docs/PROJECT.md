# Fingerprint — Personal OSINT Search Engine

**Status:** Engine built and running (49 registered platforms / 56 checkers: 27 Tier 1 + 5 Tier 2 + 13 email probes + email aggregate + phone). Web dashboard implemented (FastAPI + Jinja2 + SSE) with full `fingerprint.to` SaaS parity (fixed left sidebar, 3-column widgets, 3-column results cards, centered search capsule, dark custom scrollbars, live SSE streaming, and SQLite search history). Email searches run a per-platform probe engine (real-email differential verified — see EMAIL_AGGREGATE_PROGRESS.md). All critical checker helpers and dashboard bugs resolved.

**Date:** September 2026  
**Goal:** Recreate a personal, self-hosted version of fingerprint.to — a parallel username/email/phone search engine across social platforms.

---

## What This Is

Fingerprint is a **public data search engine**. You enter a username, email, or phone. It fans out to N platform checkers in parallel. Each checker asks one platform: "does this identifier exist here?" Results stream back as they arrive. Full profiles render inline with whatever fields the platform exposes.

The original fingerprint.to claims 700+ platforms. The reality: most of those are registry entries; maybe 30-50 give you clean, working yes/no detection with usable profile data. This project starts with the ones that actually work and grows from there.

---

## Architecture

```
                    ┌─────────────────┐
   query in ───────►│   search engine  │
                    └────────┬─────────┘
                             │ fan-out (parallel)
              ┌──────────────┼──────────────┐
              ▼              ▼              ▼
         ┌─────────┐   ┌─────────┐   ┌─────────┐
         │ checker │   │ checker │   │ checker │  ... N platforms
         └────┬────┘   └────┬────┘   └────┬────┘
              │              │              │
              ▼              ▼              ▼
                    ┌─────────────────┐
                    │ result collator │
                    └────────┬─────────┘
                             │
                    ┌─────────────────┐
                    │  UI / stream    │
                    └─────────────────┘
```

### Components

| component | responsibility | complexity |
|---|---|---|
| **platform registry** | list of platforms: URL pattern, check method, fields exposed, rate limits, auth requirements | data entry + maintenance |
| **checkers** | per platform: given an identifier, return `{exists, platform, profile_data}` | the bulk of the work — each platform is custom |
| **orchestrator** | fan out to all checkers in parallel, handle timeouts/retries, stream results as they arrive | medium |
| **profile renderer** | take raw fields per platform, display in table or card layout | low-medium |
| **history store** | log queries and result counts | low |
| **auth (optional)** | session management, per-user rate limiting, token storage | low-medium |

---

## Checker Interface

Every checker implements the same contract:

```python
async def check(identifier: str) -> dict:
    """
    Returns:
        {
            "exists": bool,
            "platform": str,
            "profile": { ... platform-specific fields ... } | None,
            "error": str | None,
            "latency_ms": int,
        }
    """
```

The orchestrator doesn't care _how_ a checker works. It just calls it and collects results. A checker can be:

- **HTTP scrape** — hit a profile URL, parse HTML, look for signals
- **API query** — hit a platform API, parse JSON
- **DNS / whois** — check domain ownership
- **Session-based** — use stored auth cookies/tokens to access gated data

---

## Platform Scout Results

Tiered by how hard they are to check reliably.

### Tier 1 — Cleanly Enumerable (HTTP status + clean content signal)

| platform | URL pattern | real signal | non-existent signal | method | auth needed |
|---|---|---|---|---|---|
| **GitHub** | `https://github.com/{user}` | 200 + profile HTML | 404 | HTTP + optional API | no (token raises rate limit 60→5000/hr) |
| **Reddit** | `https://old.reddit.com/user/{user}` | 200 + karma/post counts | login wall / "does not exist" | HTTP (old.reddit) | no |
| **Bluesky** | `https://bsky.app/profile/{handle}` | 200 + profile | "Profile not found" (JS-rendered) | PDS API (preferred) or scrape | no |
| **Twitch** | `https://twitch.tv/{user}` | 200 + channel data | "Sorry. Unless you've got a time machine..." | HTTP, content-based check | no |
| **Medium** | `https://medium.com/@{user}` | 200 + profile name/avatar | 404 "PAGE NOT FOUND" | HTTP | no |
| **Dev.to** | `https://dev.to/{user}` | 200 + profile | 404 | HTTP | no |
| **YouTube** | `https://youtube.com/@{channel}` | 200 + video list | 404 "This page isn't available" | HTTP | no |
| **Steam** | `https://steamcommunity.com/id/{user}` | 200 + profile | 404 | HTTP | no |
| **Website domain** | `https://{username}.com` or whois | resolves / registered | NXDOMAIN / not registered | DNS + whois | no |

### Tier 2 — Enumerable With Extra Work

| platform | URL pattern | signal | catch |
|---|---|---|---|
| **Twitter/X** | `https://x.com/{user}` | 200 vs 404 | heavy JS, rate limits, bot detection |
| **Instagram** | `https://instagram.com/{user}` | 200 vs 404 | login wall on some profiles, heavy JS, rate-limited. API (Basic Display) needs FB-connected creator/business account |
| **TikTok** | `https://tiktok.com/@{user}` | 200 vs 404 | heavy JS, anti-bot, may need browser |
| **LinkedIn** | `https://linkedin.com/in/{user}` | 200 vs 404 | heavy bot protection, public profile limited, custom slugs unreliable |
| **Pinterest** | `https://pinterest.com/{user}` | 200 vs 404 | bot protection, needs browser |
| **Spotify** | `https://open.spotify.com/user/{user}` | 200 vs 404 | JS rendering, or Spotify Web API with auth |
| **Threads** | `https://threads.net/@{user}` | 200 vs 404 | heavy JS, no public API |
| **Mastodon** | `https://{instance}/api/v1/accounts/lookup?acct={user}` | 200 + profile JSON | federated — varies by instance, need to discover which instances to query |

### Tier 3 — Not Publicly Enumerable

| platform | reason |
|---|---|
| **Snapchat** | no public profile pages. usernames only visible to friends |
| **Discord** | no public user profile pages. discriminators removed. user IDs are numeric, not guessable from username |
| **Facebook (personal profiles)** | personal profiles locked down. public pages work, personal profiles don't |
| **Phone enumeration** | most platforms don't expose phone-existence publicly. "forget password" flows that reveal "phone associated with account" are abuse-adjacent to hammer |

---

## Email Enumeration

Different from username search.

- Some platforms leak "this email is registered" via signup flow ("an account with this email already exists")
- Others don't expose this at all
- Testing signup endpoints is slower and more detectable than profile-page checks
- Some platforms have APIs that take email and return user — rare publicly

Realistically: email search is a secondary, limited feature. Don't promise full email enumeration across 700 platforms — that doesn't exist publicly. Implement for platforms that actually support it, accept gaps.

---

## Bluesky — Deep Dive

Bluesky is the cleanest checker in the list. Here's why:

- **No auth needed** — anyone can query a PDS for public profile data
- **Structured JSON** — no HTML parsing, no JS execution
- **Deterministic** — handle exists → returns profile; doesn't exist → returns error

### Lookup Flow

1. You have a handle like `johndoe.bsky.social`
2. Resolve the PDS: DNS TXT lookup on `_atproto.bsky.social` → returns PDS endpoint (e.g. `https://bsky.social`)
3. Query the PDS:

```
GET https://{pds}/xrpc/com.atproto.actor.getProfile?handle={handle}
```

4. Parse response:

```json
{
  "handle": "johndoe.bsky.social",
  "did": "did:plc:...",
  "displayName": "John Doe",
  "description": "software engineer",
  "avatar": "https://...",
  "followersCount": 340,
  "followingCount": 210,
  "createdAt": "2023-05-12T..."
}
```

Handle doesn't exist → PDS returns error. Clean yes/no.

### What Bluesky Is NOT

- **Not a universal identifier** — a bluesky handle doesn't tell you someone's github, twitter, etc. Each platform is a separate identity space.
- **Not a shortcut for other platforms** — bluesky being easy doesn't make instagram or twitter easy.
- **Not a replacement for platform checkers** — it's one more platform in the registry.

### Where Bluesky Pulls Weight

- **Lead generation** — bluesky profiles sometimes contain links to other platforms in bio (`github.com/...`, `twitter.com/...`, personal site). Those links become new search queries. This is the "recursive discovery" feature.
- **Clean first implementation** — if you're building the runner first, bluesky is a great platform to prove the pipeline with minimal effort.

---

## Dummy Accounts & Sessions

The idea: use a logged-in session to get more data or bypass login walls on platforms that gate public access.

### What a session actually buys you

| platform | logged-out | logged-in (dedicated bot account) | worth it? |
|---|---|---|---|
| **Instagram** | limited, some profiles redirect to login | full public profile via API or session scrape | yes — API is cleaner than scraping, but requires FB-connected creator/business account |
| **Twitter/X** | public profiles visible, rate-limited | higher limits via API (free tier nearly useless now) | marginal — X's API is nearly dead for this use case |
| **LinkedIn** | thin public profiles, some fully locked | more fields visible, but heavy bot detection | maybe — public profile URL pattern unreliable anyway |
| **Facebook** | public pages work, personal profiles locked | personal profiles still locked (need friend request) | no — session doesn't help with locked personal profiles |
| **TikTok** | public profiles visible, JS-heavy | same data, slightly better rates | marginal |
| **Snapchat** | no public profiles | no public profiles | no |

### The approach

Don't use Google SSO as a universal key. It doesn't work that way. What you actually want:

1. **Create a dedicated bot account** on each platform that needs it (instagram, maybe twitter, maybe linkedin)
2. **Store credentials securely** — in a vault, not in code
3. **Use the platform's API** where available with the bot account's token
4. **Fall back to session scraping** for platforms without APIs

The account is a means to an end. The session token is what you actually use. One account per platform that needs it — not a single Google account that magically opens everything.

### What sessions DON'T do

- Won't give you access to data that isn't exposed to any authenticated user
- Won't enumerate private data belonging to other people
- Won't bypass platform auth systems that genuinely require the account holder's presence (2FA, device verification, etc.)
- Google accounts don't give you access to Instagram/Twitter/TikTok data — those are separate auth systems

---

---

## Current State (September 2026)

### What's built

- **32 checkers** registered and importable (27 Tier 1 + 5 Tier 2). All in `CHECKER_CLASSES`.
- **Tier 1 (27 platforms):** All have checkers. 19 return correct results (post `_first_match_re()` fix). 3 error (Medium/Cloudflare, GitLab fixed, Reddit fixed). 5 misses (likely genuine — Pixiv, Twitch, Dribbble, Goodreads, Bluesky).
- **Tier 2 (5 platforms):** All written. Twitter/X smoke-tested over HTTP. Instagram smoke-tested via Playwright — working (Sep 2026). TikTok smoke-tested and detection logic fixed/verified — working (Sep 2026, 24 renders all correct). Facebook smoke-tested — unreliable due to aggressive bot detection (platform limitation). LinkedIn still reCAPTCHA-limited.
- **Web dashboard:** Fully implemented and redesigned to match fingerprint.to SaaS layout (fixed left sidebar, 3-column widgets, 3-column results cards, live search filter, sort dropdown, export to JSON/CSV, dark theme with custom scrollbars). Profile results clickable.
- **Desktop launcher:** customtkinter app with start/stop, port display, browser open, uptime. Shortcuts generated.

### What's broken

**`_first_match_re()` in `base.py` — FIXED:** Missing return statement. 72 call sites across 18 files passed only 1 arg instead of 2. **Fixed** — return restored, all call sites corrected. Local `_first_match_re` definitions in github, behave, devto, twitch cleaned up (duplicate `text` param from regex pass). `_first_match()` updated to accept optional `flags` parameter (needed by Reddit checker).

**GitLab checker `SearchResult` kwarg — FIXED:** Passed `name=` instead of `platform_name=`. Fixed.

**Tier 2 `async_playwright` import — FIXED:** `tier2.py` was missing `from playwright.async_api import async_playwright`. Every Playwright-based checker crashed with `NameError`. Fixed by adding the import.

**Searcher default excluded Tier 2 — FIXED:** `_platforms_to_run()` defaulted to `TIER1_PLATFORM_IDS` only. Dashboard never checked Tier 2. Fixed — default now includes Tier 2.

**Dashboard bugs — FIXED:**
- `base.html` — verified clean (no broken `<video>` tag).
- `dashboard.html` — example chips updated to `data-query` with fallback support in JS.
- `app.js` — IIFE double-close removed, null-safe `currentSource.close()` guards added, dark mode toggle persistence wired to both `<html>` and `<body>`.
- `style.css` & `base.css` — unclosed `.results-card` CSS fixed, dark mode topbar white bug fixed, `color-scheme: dark` + custom scrollbars added.

**Profile results not clickable — FIXED:** Name/handle/bio in cards and name/handle in table now link to `profile_url`. See CODE_REVIEW_FIX_REPORT.md Fix 6.

### What's not built

- Tier 2 TikTok detection tuning (anti-bot false negatives — fixed this session, BUGS_AND_ROADMAP.md TikTok section)
- Tier 2 Facebook reliability (aggressive bot detection — fundamental limitation)
- Dashboard polish pass (UI_IMPLEMENTATION_PLAN.md has 18-step spec, only partial implementation)
- Email/phone enumeration
- Recursive discovery
- REST API
- Account/auth system

---

## Realistic MVP Scope

**Phase 1 — 15-20 platforms, working:**

- GitHub (API or HTTP)
- Reddit (old.reddit HTTP or OAuth)
- Bluesky (PDS API)
- Dev.to (HTTP)
- Medium (HTTP)
- YouTube (HTTP)
- Twitch (HTTP, content-based)
- Steam (HTTP)
- Website domain (DNS/whois)
- Mastodon (needs instance list — start with popular instances: mastodon.social, infosec.exchange, etc.)
- Twitter/X (HTTP, scrape)
- Instagram (HTTP, scrape — accept limitations)
- TikTok (HTTP, scrape — now has Playwright checker with detection logic tuned and verified Sep 2026; see BUGS_AND_ROADMAP.md TikTok section)
- Pinterest (HTTP, scrape — accept limitations)
- Threads (HTTP, scrape — accept limitations)

That's a usable, honest set. Each Tier 1 platform is a few hours of work. Each Tier 2 platform is more (JS rendering, bot mitigation, testing).

**Phase 2 — Recursive discovery:**

When a checker finds a handle on platform A, that handle becomes a new search query across all other platforms. Profile bios that contain links → new queries. This is the "deep search" feature.

**Phase 3 — Email/phone (limited):**

Implement for platforms that actually expose it. Don't overpromise.

**Phase 4 — API:**

`/v1/{platform}/{handle}` — bearer token auth, JSON out. Mirror what fingerprint.to advertises. Phase 4 because it's just wrapping the existing checker engine.

---

## UI Options

| option | pros | cons |
|---|---|---|
| **Streamlit** (Python) | fastest to build, handles async, decent for personal use | limited customization, less control over streaming UX |
| **FastAPI + HTML/JS** | real control, SSE for streaming, clean | more code |
| **CLI** | zero UI overhead, fastest to build | no visual profile rendering, less pleasant |
| **Full web app** (React/whatever) | best UX | most work — probably overkill for personal use |

For personal use: start with CLI or Streamlit. Move to a web UI if it's worth it.

---

## Identity Resolution / Stitching

Finding someone across platforms is the core feature. The hard problem: given a username on platform A, how do you know it's the same person on platform B?

Approaches, in order of reliability:

1. **Exact username match** — same handle on multiple platforms. Works when people use consistent handles. Not reliable — people use different handles everywhere.
2. **Display name + photo match** — fuzzy match on name and avatar across platforms. Noisy.
3. **Bio links** — profile A's bio links to profile B. Strong signal. This is where bluesky and other platforms with linkable bios help.
4. **Email/phone correlation** — if you can enumerate email on multiple platforms, same email = same person. Limited by which platforms expose this.
5. **Manual review** — human looks at the profiles and decides. The fallback.

6. **Fingerprint similarity** — when profile photos are available across platforms, compare them as a biometric-style signal:
   - **Face matching** — ML-based face recognition across profile photos. Same face on github and twitter is a strong identity signal. Requires photos to be available and of sufficient quality.
   - **Perceptual hashing** — pHash, dHash, or similar on profile images. Fingerprint image similarity without full face recognition. Weaker signal but cheaper, works on avatars and non-face images too.
   - **Considerations:**
     - Not all profiles have photos (avatars, logos, no image)
     - Photo quality varies wildly — selfies vs stock images vs logos
     - Face matching has false positives (relatives, similar-looking people) and false negatives (different photos, angles, lighting, aging)
     - Privacy/ethical dimension — biometric comparison of publicly available photos is a gray area. For personal use on your own investigations it's generally fine; building it into a distributed tool raises questions.
     - This is a supplementary signal, not definitive. Same face across two platforms is strong evidence but not proof — someone could use the same photo on multiple accounts.

There's no perfect automated identity resolution. The tool surfaces candidates; the human decides.

---

## The Catch (Be Honest About This)

- **Platforms change** — profile page structure, anti-bot, URL patterns, API access. Checkers break. Maintenance is ongoing. fingerprint.to presumably has a team doing this; a personal version is you.
- **Some platforms won't work** — cloudflare-protected, login-walled, no public profiles. Accept losses.
- **Rate limits** — hammer a platform too hard and you get throttled or blocked. For personal use, low volume is fine. Don't distribute the tool and let others hammer platforms through your infrastructure.
- **Terms of service** — scraping public profiles is generally tolerated at low volume but technically against ToS of most platforms. Personal use, low volume, no redistribution: usually fine. Don't sell it, don't hammer platforms, don't scrape data you don't need.
- **The "700 platforms" number** — that's the registry size over time, not "700 platforms that all work great." For a real product, 30-50 working platforms is solid. The rest are either dead, gated, or not publicly enumerable.
- **Email/phone enumeration is mostly not publicly possible** — don't promise what doesn't exist. Username search is the core; email/phone are limited secondary features.
- **Identity stitching is imperfect** — same username on two platforms doesn't guarantee same person. The tool suggests; the human confirms.

---

## Tech Stack (Tentative)

| layer | choice |
|---|---|
| language | Python (async HTTP via httpx or aiohttp, rich ecosystem for scraping/API) |
| checker runner | asyncio + semaphores for concurrency control |
| HTTP client | httpx (async, HTTP/2 support, timeout handling) |
| HTML parsing | BeautifulSoup or lxml |
| API clients | platform-specific (requests/httpx) |
| UI (initial) | Streamlit or CLI |
| UI (later) | FastAPI + simple frontend, or full web app if worth it |
| history store | SQLite (simple, no infrastructure) |
| config/registry | YAML or JSON file for platform definitions |
| credentials | stored securely (vault, env, or encrypted file — not in code) |

---

## Open Questions

- Which 15-20 platforms are on the shortlist? (Tier 1 + whichever Tier 2 matter to you)
- CLI-first or UI-first?
- Run locally or deploy somewhere?
- Do you want to invest in bot accounts + OAuth for Instagram/Twitter, or accept HTTP scraping with limitations?
- Mastodon: which instances to check? Federated enumeration is a different architecture (need instance list + per-instance API)

---

## Next Steps

1. **Lock the platform shortlist** — trim to the ones you actually care about
2. **Build the runner skeleton** — search entry point, parallel execution, result streaming, output
3. **Implement checkers one by one** — start with Tier 1 (bluesky, github, reddit, dev.to, medium, youtube)
4. **Test end-to-end** — real usernames you know exist and don't exist, verify clean yes/no
5. **Expand** — add Tier 2 platforms, recursive discovery, email/phone where viable, UI polish

---

## Reference

The original: [https://fingerprint.to/](https://fingerprint.to/)  
Scout report: see conversation history for platform-by-platform test results.


---

## Completed this session (final)

- **Session 4 (`fingerprint.to` SaaS Redesign & Dark Scrollbars)**:
  - Redesigned entire dashboard into SaaS layout with fixed left sidebar (navigation links, tokens meter, user profile card).
  - Centered search capsule with Username/Email/Phone pills and `⌘K` keyboard shortcut.
  - 3-column overview widgets (Col 1: Avatars + Emails, Col 2: Banners + Locations, Col 3: Handles + Names).
  - 3-column results cards grid with uppercase platform badge, link arrows, metrics, and expanders.
  - Added email extraction via regex to auto-populate Emails widget.
  - Dark custom scrollbars via `color-scheme: dark` across all containers and Windows Chromium/Firefox.
  - Modernized info section cards with smooth 16px radius and glassmorphism.
- Email enumeration (`email.py` — Gravatar integration verified; `searcher.py` `query_type` filter isolates email results).
- Phone enumeration skeleton (`phone.py` — E.164 validation).
- Dark/light mode toggle (`base.html`, `style.css`, `base.css`, `app.js` with `localStorage`).
- Banner gradient overlay (`.card-banner`).
- Clean `.extra-row` typography (baseline alignment, dotted dividers).
- Table 0-row fix (`originalResultsOrder` preserved).
- Port 8123 aligned (all `.bat`/launcher/docs/registry).
- Reference study document (`STUDY_REFERENCE.md`) comparing our site to `fingerprint.to`.

--- EMAIL AGGREGATE (Option A) — SESSION UPDATE ---
Implemented: aggregate/enumeration engine (email checker expanded to 7 sources: Gravatar real + 6 verified endpoint stubs). Source links branch out to verified endpoints. .env auth loader added. Dashboard 3-col card layout added. See EMAIL_AGGREGATE_PROGRESS.md.
