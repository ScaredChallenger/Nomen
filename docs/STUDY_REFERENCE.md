# Fingerprint.to Study — Search Engine Architecture & Design Reference

**Source:** `https://fingerprint.to/` (public marketing site) + reference images.
**Purpose:** Study how fingerprint.to's search engine, dashboard UI, and feature set work — for comparison with our Fingerprint project (36 platforms). Not all 700+ platforms are individually verifiable from public sources; the claim may include aggregated/indexed lookups rather than 700 distinct checkers.

---

## 1. Search types — what they support

From the homepage (`/`) and `dashboard.html` equivalents on fingerprint.to:

- **Username** — primary. Searches across all 700+ platforms. The default tab is active.
- **Email** — secondary. Active (not disabled in reference). Used for email enumeration / Gravatar-style profile lookup.
- **Phone** — secondary. Active (not disabled in reference). Phone number lookup.

Our current state: Email/Phone feature skeleton complete (`email.py` Gravatar; `phone.py` E.164 skeleton), tabs enabled (`dashboard.html` `disabled` removed), `searcher.py` filters by `query_type`, `app.js` sends `type=` in `/stream` URL.

## 2. Search engine claims — "700+ platforms"

The reference claims:
- `700+ platforms` (homepage hero: "Search Public Profiles Across 700+ Platforms")
- Categories mentioned: "Social, gaming, dev tools, forums"
- Real-time results: "Every platform checked independently. Results stream..."
- Average search: `10s avg search` (homepage stat)
- `0` cost to start (`$0 to start` stat)

Our current state: 36 registered platforms (27 Tier 1 + 5 Tier 2 + 4 new: email, phone, plus previous additions). The "700+" claim likely includes:
- Aggregated/indexed social profiles (not individual checker classes per platform)
- Subdomain / domain searches that resolve multiple profiles
- Recursive discovery that expands results exponentially
- Potential third-party data integrations (not visible in open-source code)

The reference's `UI_IMPLEMENTATION_PLAN.md` notes: "Username only for v1. Email/phone enumeration: out of scope." Our email/phone feature now goes beyond the reference's v1 spec.

## 3. Dashboard structure — sections and flow

From the web_extract (`fingerprint.to/`) and reference images:

1. **Hero / Search header** — `Search Public Profiles Across 700+ Platforms`. Input: username/email/phone. Search button. Small legal line (`Terms`, `Privacy Policy`, `Opt out`).
2. **How it works** (`HOW IT WORKS`) — 3 steps: `Pick your lookup` (username/email/phone), `Watch results stream`, `Explore findings`.
3. **Capabilities** (`CAPABILITIES`) — 4 feature cards: `Real-time results`, `Recursive discovery`, `700+ platforms`, `Table & card views`. Each has an icon, title, and short description.
4. **Full profiles preview** (`FULL PROFILES`) — Example profile card showing: banner image, avatar, platform icon + name (`GitHub`), display name (`Michael Carter`), handle (`@user`), bio/description (`Staff engineer · building tools...`), stats (`3.1K Followers`, `184 Following`, `287 Posts`), meta (`Location: Portland, OR`, `Joined: Mar 12, 2014`, `Last active: Apr 22, 2025`), `+7 more fields` expand button (reveals `pinned repos`: `demo-grep`, `fingerprint-cli`, `dotfiles` — with descriptions, stars, language), `Organizations` section (`fingerprintexample-orgdemo-osint` with `contributions last year: 1,842`, `top language: Rust`, `sponsoring: 14`, `company: @fingerprint`).
5. **Security** (`SECURITY`) — 4 cards: `Credentials protected at rest` (bcrypt), `Public data only` (no hacking), `Full audit trail` (search history), `Your data, your call` (opt-out/removal form).
6. **Search history** — table with columns: `Query` (clickable button to re-search), `Type` (badge: `username`/`email`/`phone`), `Found`, `Time`.
7. **Marketing / info sections** — `API COMING SOON` section with Go code example (`fasthttp`), showing `/v1/{platform}/{handle}` endpoint with `Authorization: Bearer fp_live_xxxxxxxxxxxxxxxx`. `Pricing` link. `OSINT` reference (`OSINT search tools`).

Our current dashboard matches the basic structure but is missing:
- The `Full profiles` preview section is a static mock (the reference shows a real profile with banner, avatar, stats, meta, extra fields, organizations — ours has the same layout but with placeholder content for some fields)
- The `API COMING SOON` section (not implemented — `UI_IMPLEMENTATION_PLAN.md` lists REST API as future)
- The expanded fields content (pinned repos, organizations, contributions) — our `.extra-row` renders basic fields but doesn't show pinned repos or organization details
- The `Unlock Profiles and Extra Fields` banner (`Unlock` button with `paid plan` reference) — not implemented

## 4. UI style observations (for fine-tuning)

From the reference images and CSS variables:

- **Color palette (dark mode)**: Black (`#0f0e11`) background for `.main-content`; dark gray (`#16151a`) for cards; medium gray (`#2a2a32`) for borders; white (`#eae8e0`) for primary text; muted gray (`#96928e`) for secondary; light gray (`#6e6a62`) for faint; blue accent (`#5b8dff`); soft blue (`#1a2d4d`) for badges; green (`#15803d`) for hits; red (`#dc2626`) for errors.
- **Typography**: Large bold title (`Search Public Profiles Across 700+ Platforms` — `font-size: 30px`, `font-weight: 650`, `letter-spacing: -0.02em`, `line-height: 1.15`). Subtitle (`font-size: 15px`, `line-height: 1.6`, muted color).
- **Card design**: White/light card background (`#ffffff`), rounded (`border-radius: 18px`), subtle shadow (`box-shadow: 0 4px 14px rgba(0,0,0,0.06)`). Banner image at top (`height: 88px` or `100px` after our fix, `background-size: cover`), avatar overlapping the banner (`position: absolute`, `bottom: -36px`, `z-index: 1`), clean stats layout (inline labels), meta section with `label`/`value` pairs.
- **Extra fields**: `+7 more fields` button expands a hidden `.extra-row` list. Each row has `label` (muted, capitalized) and `value` (standard color). Rows have subtle dividers (`border-bottom: 1px dotted` after our fix).
- **Table view**: Columns: `Platform`, `Name`, `Handle`, `Followers`, `Location`, `Joined`, `Active`, `Link` (`Open`). Rows have hover state (`background: var(--surface-2)`).
- **Platform sidebar**: List of platforms with `platform-item` (name) and `platform-item-count` (hit count badge). `platform-item-selected` has `accent-soft` background. Click filters results.
- **Theme toggle**: Our addition (`◐`/`◑` icon) — the reference doesn't have a visible toggle but uses a dark theme by default (the homepage is black in the reference images; our site is light by default with `.dark` optional). The user can click to switch.

## 5. What our site has that the reference doesn't (or vice versa)

**Our site has:**
- Email/Phone enumeration (reference only mentions it in the hero subtitle; our feature is implemented with skeleton checkers)
- Interactive dashboard with live SSE stream (verified working)
- Desktop launcher (`.exe` / `.vbs`) — not part of reference
- Dark/light mode toggle with persistence — reference appears to use dark by default; ours has optional toggle
- `PLATFORMS` registry with 36 registered platforms (reference claims 700+; ours is accurate at 36)

**Reference has (not fully in ours):**
- `API COMING SOON` endpoint documentation (`/v1/{platform}/{handle}`)
- Expanded profile preview (pinned repos, organizations, contributions) — our `.extra-row` is basic (label/value pairs)
- `Unlock Profiles` / `paid plan` banner (feature gating — not implemented)
- More marketing copy (`How it works`, `Capabilities`, `Full profiles`, `Security` sections are present in ours but less polished)
- The homepage is a landing page; our `/` is the dashboard (reference has separate landing and `/dashboard/search`)

## 6. Design gaps for fine-tuning (UI polish)

Based on comparison with reference (`fingerprint.to/`):

1. **Banner gradient overlay** — added (`linear-gradient` + `multiply` blend). The reference has subtle darkening at bottom of banner; our `.card-banner` now has this.
2. **Extra fields typography** — added (`padding`, `border-bottom`, `align-items: baseline`). Reference shows clean two-column rows with faint dividers.
3. **Card hover / interaction polish** — reference cards have clean borders, consistent spacing, and a polished look. Our cards have similar structure but could benefit from refined spacing and typography.
4. **Dark theme consistency** — the reference's homepage (`/`) is fully dark; our site uses light by default with `.dark` optional. The user can click the toggle for dark mode.
5. **Table 0-row bug** — fixed (`originalResultsOrder` preserved).
6. **Email isolation** — verified (`email` filter only shows `email` checker results).
7. **Port alignment** — `8123` (aligned across all files).

---

## References

- `https://fingerprint.to/` (homepage / landing)
- `https://fingerprint.to/dashboard/search` (dashboard with search, results, cards, table, sidebar, info sections)
- `https://fingerprint.to/pricing` (pricing / paid plans — not fetched)
- `https://fingerprint.to/contact?type=removal` (opt-out / removal form — mentioned in reference copy)
- Our docs: `BUGS_AND_ROADMAP.md` (current bugs/roadmap), `UI_IMPLEMENTATION_PLAN.md` (UI build plan), `REAL_PROFILE_SMOKE_TEST.md` (platform verification), `DASHBOARD_SMOKE_TEST.md` (interactive smoke test results), `LANE_A_FINAL.md` (checker fix summary), `NEXT_SESSION.md` (current session status).
