# Platform Checklist & Planning

All platforms evaluated for Fingerprint. Status, URL patterns, detection methods, planning notes.

## Legend

| Status | Meaning |
|---|---|
| ✅ Working | Checker implemented, smoke tested, in Tier 1 set |
| 🔧 Needs work | Checker exists but needs fixes or re-testing |
| 📋 Planned | Not written yet, but viable detection approach identified |
| ⏸️ Blocked | Cloudflare/bot wall/auth/login wall prevents reliable checking |
| ❌ N/A | No public profile to enumerate |
| ❓ Unknown | Need to probe before deciding |

---

## ✅ Tier 1 — Working (29 platforms)

### Social

| Platform | URL Pattern | Detection | Auth | Notes |
|---|---|---|---|---|
| GitHub | `github.com/{user}` | HTTP 200/404 + API | Optional token | API gives structured data, higher rate limits |
| Bluesky | `bsky.app/profile/{handle}` | PDS API (AT Protocol) | No | DNS TXT → PDS → getProfile |
| Reddit | `old.reddit.com/user/{user}` | HTTP karma counts | No | Uses old.reddit; new Reddit JS-walled |
| Medium | `medium.com/@{user}` | HTTP title/text | No | Cloudflare blocks some requests |
| Dev.to | `dev.to/{user}` | HTTP 200/404 | No | Clean detection |
| Twitch | `twitch.tv/{user}` | HTTP content (JSON) | No | Both 200; broadcaster_login for detection |
| YouTube | `youtube.com/@{channel}` | HTTP 200/404 | No | Channel handle lookup |
| SoundCloud | `soundcloud.com/{user}` | HTTP 200/404 | No | Clean detection |
| Tumblr | `tumblr.com/{user}` | HTTP 200/404 | No | Blog-style; posts count available |
| Flipboard | `flipboard.com/@{user}` | HTTP title | No | "Name (@handle) on Flipboard" |
| Linktree | `linktr.ee/{user}` | HTTP title | No | "Page Not Found" vs real |
| Carrd | `{user}.carrd.co` | HTTP 200/404 | No | One-page site builder |

### Developer / Code

| Platform | URL Pattern | Detection | Auth | Notes |
|---|---|---|---|---|
| GitLab | `gitlab.com/{user}` | HTTP 200/404 | No | Similar to GitHub |
| Hashnode | `hashnode.com/{user}` | HTTP 200/404 | No | Dev blogging platform |
| Substack | `substack.com/@{user}` | HTTP 200/404 | No | Newsletter platform |

### Video / Streaming

| Platform | URL Pattern | Detection | Auth | Notes |
|---|---|---|---|---|
| YouTube | `youtube.com/@{channel}` | HTTP 200/404 | No | Channel handle |
| Twitch | `twitch.tv/{user}` | HTTP content | No | See social section |
| Vimeo | `vimeo.com/{user}` | HTTP title/content | No | og:title differs for real profiles |

### Audio / Music

| Platform | URL Pattern | Detection | Auth | Notes |
|---|---|---|---|---|
| SoundCloud | `soundcloud.com/{user}` | HTTP 200/404 | No | See social section |
| Bandcamp | `bandcamp.com/{user}` | HTTP 200/404 + title | No | "Name's collection \| Bandcamp" |
| Discogs | `api.discogs.com/users/{user}` | API 200/404 | No | API endpoint; clean JSON |
| Last.fm | `last.fm/user/{user}` | HTTP title | No | "username's Music Profile \| Last.fm" |

### Creative / Design / Art

| Platform | URL Pattern | Detection | Auth | Notes |
|---|---|---|---|---|
| Behance | `behance.net/{user}` | HTTP title/content | No | Cloudflare-sensitive |
| Dribbble | `dribbble.com/{user}` | HTTP 200/404 | No | Design portfolio |
| ArtStation | `artstation.com/{user}` | HTTP 200/404 | No | Artist platform |
| DeviantArt | `deviantart.com/{user}` | HTTP 200/404 | No | Old but active |

### Publishing / Blogging

| Platform | URL Pattern | Detection | Auth | Notes |
|---|---|---|---|---|
| Medium | `medium.com/@{user}` | HTTP | No | See social section |
| Substack | `substack.com/@{user}` | HTTP 200/404 | No | Newsletter platform |
| Hashnode | `hashnode.com/{user}` | HTTP | No | See developer section |
| WordPress.com | `{user}.wordpress.com` | HTTP 200/404 | No | Vanity URLs may not resolve |
| Blogger | `{user}.blogspot.com` | HTTP 400 (bug) | No | URL pattern broken; needs fix |
| Tumblr | `tumblr.com/{user}` | HTTP | No | See social section |

### Commerce / Marketplace

| Platform | URL Pattern | Detection | Auth | Notes |
|---|---|---|---|---|
| Patreon | `patreon.com/{user}` | HTTP 200/404 | No | "Not found \| Patreon" |
| Etsy | `etsy.com/shop/{user}` | HTTP | No | Cloudflare blocks; status unstable |
| eBay | `ebay.com/{user}` | HTTP | No | Cloudflare blocks; status unstable |
| Fiverr | `fiverr.com/{user}` | HTTP | No | "Page not found - Fiverr" detection |
| Ko-fi | `ko-fi.com/{user}` | HTTP title | No | "Name's profile" vs "Ko-fi \| Make money..." |
| Wellfound | `wellfound.com/{user}` | HTTP 200/404 | No | "Name \| Wellfound" vs "Page not found" |
| Clutch | `clutch.co/profile/{user}` | HTTP | No | Cloudflare blocks; status unstable |

### Professional / Business

| Platform | URL Pattern | Detection | Auth | Notes |
|---|---|---|---|---|
| LinkedIn | `linkedin.com/in/{user}` | HTTP/JS | No (better with session) | Bot detection aggressive; limited public data |
| Wellfound | `wellfound.com/{user}` | HTTP | No | See commerce section |
| Clutch | `clutch.co/profile/{user}` | HTTP | No | See commerce section |

### Travel / Review

| Platform | URL Pattern | Detection | Auth | Notes |
|---|---|---|---|---|
| TripAdvisor | `tripadvisor.com/Profile/{user}` | HTTP 200/404 | No | Reviewer profiles |
| Goodreads | `goodreads.com/user/show/{user}` | HTTP title | No | "username (N books) \| Goodreads" |

### Community / Forum

| Platform | URL Pattern | Detection | Auth | Notes |
|---|---|---|---|---|
| Reddit | `old.reddit.com/user/{user}` | HTTP | No | See social section |
| Something Awful | `somethingawful.com/forum/profile/{user}` | HTTP 200 | No | Returns "Something happened" for both real/fake; needs fix |
| Newgrounds | `newgrounds.com/portal/view/{user}` | HTTP | No | NG Guard blocks requests |
| GameJolt | `gamejolt.com/{user}` | HTTP 200/404 | No | Generic page for both real/fake; needs URL fix |
| itch.io | `itch.io/{user}` | HTTP 404 | No | Generic page for both real/fake; needs URL fix |

### Fitness / Sports

| Platform | URL Pattern | Detection | Auth | Notes |
|---|---|---|---|---|
| Strava | `strava.com/athletes/{id}` | HTTP | No | Needs numeric ID; URL pattern needs ID resolution |
| AllTrails | `alltrails.com/user/{user}` | HTTP | No | Hiking profiles |
| TrainingPeaks | `trainingpeaks.com/{user}` | HTTP | No | Athlete profiles |

### Bookmarking / Social Magazine

| Platform | URL Pattern | Detection | Auth | Notes |
|---|---|---|---|---|
| Pinterest | `pinterest.com/{user}` | HTTP/JS | No | Bot protection; needs browser |
| Flipboard | `flipboard.com/@{user}` | HTTP | No | See social section |
| Mix (StumbleUpon) | `mix.com/{user}` | HTTP | No | Lower activity platform |

### Dating

| Platform | URL Pattern | Detection | Auth | Notes |
|---|---|---|---|---|
| OkCupid | `okcupid.com/profile/{user}` | HTTP 200/404 | No | Public profiles |
| POF | `dating.pof.com/{user}` | HTTP 200/404 | No | Public profiles |
| Tinder | — | — | — | ❌ No public profile pages |
| Bumble | — | — | — | ❌ No public profile pages |
| Hinge | — | — | — | ❌ No public profile pages |

---

## ⏸️ Blocked / Deferred

### Cloudflare / Bot Protection

| Platform | Issue | Approach |
|---|---|---|
| Twitter/X | JS-heavy, rate-limited, bot detection | JS rendering (playwright) or session scraping |
| Instagram | Login wall; heavy rate limiting | Session scraping or Basic Display API (FB-connected account needed) |
|| TikTok | JS-heavy, anti-bot — has Playwright checker in tier2.py with detection logic tuned and verified Sep 2026 (visible-text signal + real-profile-content wait; 24 renders all correct) | Playwright/browser rendering via tier2.py; residential proxy may still be needed for some use cases |
| LinkedIn | Aggressive bot detection; limited public data | Session scraping; public profile URL unreliable |
| Pinterest | Bot protection | Playwright/browser rendering |
| Facebook (pages) | Custom URLs; some pages restricted | HTTP with browser UA may work; custom URL detection hard |
| Etsy | Cloudflare blocks | Need browser or different approach |
| eBay | Cloudflare blocks | Need browser or different approach |
| Clutch | Cloudflare blocks | Need browser or different approach |
| Quora | Cloudflare captcha wall | Cannot distinguish real from fake |
| Discogs (web) | Cloudflare blocks web; API works | Use API endpoint (already done) |
| Letterboxd | Cloudflare blocks | Need browser |

### URL Pattern Issues

| Platform | Current Pattern | Issue | Next Probe |
|---|---|---|---|
| WordPress.com | `{user}.wordpress.com` | Vanity URLs don't resolve | Try `/?author={user}`, `/u/{user}` |
| Blogger | `blogger.com/profile/{user}` | 400 error | Find correct profile URL |
| GameJolt | `gamejolt.com/{user}` | Generic page for both | Try `/users/{user}`, `/~{user}` |
| itch.io | `itch.io/{user}` | Generic page for both | Try `/users/{user}`, `/~{user}` |
| Something Awful | `somethingawful.com/forum/profile/{user}` | "Something happened" for both | Find correct profile URL |
| Mixcloud | `mixcloud.com/{user}` | Identical response real/fake | Find different signal or skip |
| Strava | `strava.com/athletes/{id}` | Needs numeric ID | Find ID resolution approach |

### Login Wall / Auth Required

| Platform | Issue | Approach |
|---|---|---|
| Facebook (personal) | Personal profiles locked; only public pages accessible | Search public pages only |
| Snapchat | No public profile pages | N/A |
| Discord (user profiles) | No public user profile pages | N/A |
| WhatsApp | Phone-based; no public username | N/A |
| Signal | Phone-based; no public profiles | N/A |
| Telegram (some users) | Only checkable if user has public username set | Partial — works for users with public usernames |
| Steam (some users) | Vanity URL vs numeric ID; login wall possible | Handle vanity URL; document limitation |

---

## ❌ Not Possible — No Public Profiles

- Snapchat
- Discord (user profiles)
- WhatsApp
- Signal
- iMessage/FaceTime
- WeChat
- KakaoTalk
- LINE (some users)
- MySpace (still exists, very low activity, unreliable)

---

## Dead / Defunct

- Vine (shut down 2017)
- Google+ (shut down)
- Path (dead)
- Friendster (dead)
- Orkut (dead)
- Periscope (shut down 2021)
- Mixer (shut down 2020)
- Lanyrd (defunct)
- Ello (niche, very low activity)
- Vero (limited public profiles; niche)

---

## 📋 Planning — Next Steps

### Priority Tier 2 Checkers

1. **Twitter/X** — highest priority; needs JS rendering or session scraping
2. **Instagram** — high priority; login wall is main issue; Basic Display API possible
3. **TikTok** — high priority; JS-heavy, anti-bot; would need playwright
4. **LinkedIn** — medium priority; bot detection aggressive; limited data gains
5. **Facebook Pages** — medium priority; custom URL detection is hard part

### URL Pattern Fixes Needed

- [ ] Blogger — find correct profile URL pattern
- [ ] GameJolt — find correct profile URL pattern
- [ ] itch.io — find correct profile URL pattern
- [ ] Something Awful — find correct profile URL or accept as not checkable
- [ ] WordPress.com — find pattern that resolves vanity URLs
- [ ] Mixcloud — find different detection signal or skip
- [ ] Strava — find ID resolution approach or skip

### Known Bugs to Fix

- [ ] Medium — Cloudflare challenge returns error instead of miss; need to handle gracefully or use API
- [ ] Etsy/eBay/Clutch — Cloudflare blocks; status unstable; need browser or different approach
- [ ] Quora — Cloudflare captcha wall; cannot distinguish real from fake
- [ ] Letterboxd — Cloudflare blocks; need browser

### Features to Add

- [ ] CLI flag to enable specific Tier 2 platforms
- [ ] Session/cookie support for login-walled platforms
- [ ] Playwright integration for JS-heavy platforms (Twitter, Instagram, TikTok)
- [ ] Recursive deep search (profile links → new queries)
- [ ] Identity stitching suggestions
- [ ] Web UI (Streamlit or FastAPI)
- [ ] Search history (SQLite)
- [ ] Config file (`fingerprint.yaml`)
- [ ] Email enumeration (for platforms that expose "email taken" signal)
- [ ] Expand domain checker TLD variants (.dev, .app, .xyz, etc.)
