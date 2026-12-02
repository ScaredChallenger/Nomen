# Fingerprint Dashboard UI — Implementation Plan

**Status:** Fully implemented (Steps 1–18 complete + Session 4 fingerprint.to SaaS redesign). Updated September 2026.
**Goal:** Recreate the fingerprint.to dashboard experience for personal use — a FastAPI web UI with SSE streaming, profile cards, table/card views, platform filters, search history, and the surrounding marketing/security sections.

This document is the roadmap. Read it before writing any UI code. Each step is concrete and ordered so the build stays coherent instead of drifting into one-off decisions.

---

## What we're recreating

From the fingerprint.to dashboard, the essential pieces:

1. **Search header** — tabs for username / email / phone, text input, search button. For v1, username only; email and phone are future work.
2. **Streaming results** — hits appear as they arrive, not after the entire search finishes. Each platform result shows platform name + status (FOUND / —) in real time.
3. **Results panel** — the main area with profile cards or a table, a count + duration header ("38 profiles found · 2.8s"), and a platform filter sidebar.
4. **Profile cards** — banner, avatar, platform favicon + name, display name, username, bio or description, key stats (followers, following, posts, joined date, location), and a "+N more fields" expand for the rest.
5. **Table view** — rows with platform, followers, location, created date, active time.
6. **Card view** — stacked cards like fingerprint.to's demo.
7. **Platform filter sidebar** — list of platforms with hit counts, click to filter.
8. **Search history** — recent queries with type, status, time.
9. **Marketing / info sections** — "How it works," "Capabilities," "Full profiles," "Security." Static copy for now; matches the fingerprint.to tone.
10. **Favicon images** — per-platform icons from the Google favicon service or a fallback.

---

## Tech decisions (locked for v1)

| Decision | Choice | Why |
|---|---|---|
| Backend | FastAPI | Already installed, async-friendly, SSE support via sse-starlette |
| Templates | Jinja2 | Already installed, simple, good for the initial page |
| Streaming | SSE (EventSource) | Matches fingerprint.to's real-time streaming behavior |
| History storage | SQLite | Simple, no extra infra, listed in PROJECT.md as the intended approach |
| Styling | Hand-rolled CSS | No framework dependency; full control over the fingerprint.to look |
| Favicons | Google favicon service + fallback | No local assets needed; works for any platform with a domain |
| Search type | Username only for v1 | Email/phone enumeration not implemented yet |

Out of scope for v1: accounts, billing, opt-out flow, REST API, email/phone search, recursive discovery. Those are separate features. This doc is only about the dashboard UI.

---

## Step 1 — Project structure

Create the web package and directories:

```
fingerprint/web/
├── __init__.py
├── app.py            # FastAPI app, routes, SSE endpoint
├── history.py        # SQLite history helpers
├── templates/
│   ├── base.html     # base layout, nav, footer, shared CSS/JS includes
│   └── dashboard.html  # main dashboard page
└── static/
    ├── css/
    │   └── style.css
    └── js/
        └── app.js
```

Why split base and dashboard: base holds the shared chrome (nav, footer, CSS, JS, fonts), dashboard holds the unique page content. Any future pages reuse base.

---

## Step 2 — Backend skeleton

In `app.py`:

- Create the FastAPI app.
- Mount `/static` for CSS/JS.
- Set up Jinja2 templates pointing at `templates/`.
- Add a `GET /` route that renders `dashboard.html`.
- Add a `GET /stream` SSE route that accepts `q`, `type`, optional `platforms`, `timeout`, `concurrency`.

For the SSE route, the handler starts an async search via `Searcher`, then yields one SSE event per result as they arrive (`result` event), and a final `done` event with summary info (duration, hits, total, per-platform counts).

The SSE event shape:

- `result` → `{platform_id, platform_name, exists, latency_ms, profile, profile_url, error}`
- `done` → `{query, query_type, duration_ms, hits, total, platform_hits, completed_at}`

Keep the SSE generator async and yield immediately. Do not wait for the whole search to finish. That's the whole point.

---

## Step 3 — SQLite history

In `history.py`:

- One table: `searches(id, query, query_type, started_at, completed_at, duration_ms, hits, total)`.
- Functions: `log_search(...)`, `get_recent(limit)`, `clear_history()`.
- Log only query metadata, not full results. This matches fingerprint.to's stated approach: "The query and result count are saved to your history; the findings are returned to your browser without creating a stored archive."

The dashboard page reads recent searches and displays them in a history panel. Every search that completes through the SSE endpoint should be logged.

---

## Step 4 — Base layout

In `templates/base.html`:

- HTML5 doc, UTF-8.
- Title: "Fingerprint — Public Data Search Engine."
- Meta description, viewport tag.
- Favicon: a simple fingerprint or search icon, or the Google favicon route if a static asset isn't ready yet.
- CSS link to `/static/css/style.css`.
- JS link to `/static/js/app.js` at the end of body.
- Top navigation bar: "Fingerprint" wordmark on the left, right side has "Social Search" active tab and maybe "Dashboard," "Pricing," "Blog" placeholders.
- Footer: links to About, Blog, Contact, Privacy, Terms, Opt Out. Matches fingerprint.to's footer structure.
- A content block `{% block content %}{% endblock %}` where dashboard.html injects the page.

The nav should look calm and professional. No heavy gradients, no oversized logos. A simple wordmark plus a horizontal nav row is enough.

---

## Step 5 — Dashboard page shell

In `templates/dashboard.html`, extending base:

- A hero/search section at the top:
  - Three tabs: Username, Email, Phone. Username active. Email and Phone disabled or marked as future for now.
  - A text input.
  - A search button.
  - A small legal line under the input: "By using this search you agree to our Terms and Privacy Policy. Don't want to appear in search results? Opt out." Match fingerprint.to's wording closely.
- Below the search section, a results area that starts empty:
  - A results header placeholder: "X profiles found · Ys" — filled by JS once the search completes.
  - A platform filter sidebar on the left or top depending on screen width.
  - A main results panel that toggles between card and table view.
- Below the results, the static sections:
  - "How it works" — three steps: Pick your lookup, Watch results stream, Explore findings.
  - "Capabilities" — real-time results, recursive discovery, 700+ platforms, table & card views.
  - "Full profiles" — copy about bio, banner, follower counts, joined dates, expanding fields.
  - "Security" — public data only, audit trail, privacy, credentials at rest.
- A history panel on the side or lower down with recent searches.

The page should look like one coherent document, not a collection of unrelated blocks. Spacing, type scale, and section rhythm should carry across the whole page.

---

## Step 6 — CSS foundation

In `static/css/style.css`:

Start with the basics, not final polish:

- Reset/normalize basics: box-sizing, margins on body, default font.
- Define CSS custom properties for the palette:
  - Background neutral
  - Surface/card neutral
  - Text dark
  - Text muted
  - Primary color for links and buttons
  - Found/hit color
  - Miss/empty color
  - Border color
- Define a type scale using custom properties:
  - `--text-xs`, `--text-sm`, `--text-base`, `--text-lg`, `--text-xl`, `--text-2xl`, `--text-3xl`
- Define a spacing scale:
  - `--space-1` through `--space-8` or similar, used consistently everywhere.
- Define a container max-width for readable content.
- Set base body font, line-height, color.
- Set link styles, button styles, input styles, card styles, badge styles.

Do not jump straight to component styles. Establish the system first so the rest of the UI inherits from one set of rules.

---

## Step 7 — Search UI

The search section should feel like the fingerprint.to hero:

- Tabs: underline or subtle background indicator for the active tab.
- Input: clean, large enough to be the focus of the section, with a clear border and hover/focus state.
- Button: primary color, clear label like "Search" or "Search profiles."
- The legal line below the input should be small and muted, not competing with the input.

The input and button should sit together visually, not float apart. Alignment matters here — this is the first thing people see.

---

## Step 8 — SSE client and live result rendering

In `static/js/app.js`:

- Listen for tab switches (username/email/phone). For v1, only username does anything.
- On search:
  - Connect to `/stream?q=...&type=username` via `EventSource`.
  - On `result` events:
    - If `exists` is true, render or update a profile card/row.
    - If `exists` is false, optionally show a small miss indicator in the streaming list.
    - Update the platform filter counts live.
  - On `done` event:
    - Show the final count + duration in the results header.
    - Enable view toggle, filters, export placeholder.
  - On error or close, show a friendly error state.

The streaming list is the small real-time panel fingerprint.to shows during the search — platform favicon + name + FOUND/—. As results stream in, that panel updates immediately. The main results panel can start empty and populate as hits arrive, or show a "searching…" state until the first hit.

A good approach: the streaming panel shows every platform as it completes, hit or miss. The main results panel only shows hits. That matches the fingerprint.to UX — you see the check progress in one place and the actual profiles in another.

---

## Step 9 — Platform filter sidebar

The platform filter sidebar lists platforms that had at least one hit, with counts. It should:

- Update live as results stream in.
- Be sortable or at least ordered sensibly (by count or alphabetically).
- Let you click a platform to filter the main results to that platform only.
- Have a "Clear filters" control when a filter is active.

For v1, the filter is client-side. The SSE `done` event already includes `platform_hits`, and each `result` event updates counts as it arrives.

---

## Step 10 — Profile card

The profile card is the main unit of the results panel. It should include:

- Banner image if `banner_url` is available; otherwise a neutral background.
- Avatar image if `avatar_url` is available, placed over the banner or below it depending on layout.
- Platform favicon + platform name.
- Display name.
- Username, prefixed with `@` when appropriate.
- Bio or description, if available.
- Key stats row: followers, following, posts, joined date, location — show only the fields that exist.
- A "+N more fields" toggle that expands the rest of the profile fields.

**Clickable profile text (implemented Sep 2026):** The display name, `@handle`, and bio/description in the card, plus the name and handle cells in the table view, are now clickable and open the platform profile URL (`profile_url`) in a new tab. Hover shows accent color + underline. When a result has no `profile_url`, the text stays plain (no dead clicks).

The "+N more fields" behavior:

- Count how many fields are hidden after the initial visible set.
- Show a toggle like "+3 more fields."
- On expand, render the remaining fields as a simple list: label — value.

Keep the card layout calm and readable. No crowded stacking. Give the avatar and banner room. Let the text breathe.

---

## Step 11 — Table view

The table view shows hits as rows with columns like:

- Platform (favicon + name)
- Display name / username
- Followers
- Location
- Created / joined date
- Active / last seen
- Profile URL or a link to the platform

The table should be sortable by at least one or two columns if that's easy; if not, it's still fine as a static table for v1. Don't overreach.

The table and card views should share the same underlying result data — only the rendering differs. That keeps the JS simpler.

---

## Step 12 — Card/Table toggle

A toggle lets the user switch between card and table views. It should:

- Be visible once results exist.
- Remember the current view while the page is open.
- Not require a page reload.
- Look like a small control, not a loud feature.

This is a minor UI element but it should still feel deliberate. Pick one visual treatment and use it consistently.

---

## Step 13 — Search history panel

The history panel shows recent searches from SQLite:

- Query text
- Query type (username/email/phone)
- Status or hit count
- Time ago

Each history item can be clicked to re-run the search, or just to view it. For v1, clicking reloads the same query in the search UI.

The history panel should be compact and secondary to the main search. It's useful, not the hero.

---

## Step 14 — Static copy sections

Add these sections with copy that matches fingerprint.to's tone and content. They are static HTML for v1; no dynamic data needed.

### How it works

Three steps:

1. Pick your lookup — username, email, or phone.
2. Watch results stream — sources checked in parallel, hits appear as they're confirmed.
3. Explore findings — dig into profiles, cross-reference, filter and sort.

Use the three-step visual layout fingerprint.to uses: numbered step, short heading, short description.

### Capabilities

Sections:

- Real-time results — every platform checked independently, results stream to your screen as they arrive.
- Recursive discovery — new usernames and emails trigger fresh searches. (Mark as a future feature if not implemented yet.)
- 700+ platforms — social, gaming, dev tools, forums. (Use the real count from the registry for v1, not 700.)
- Table & card views — full profiles with followers, bios, locations.

### Full profiles

Copy about extracting every field a platform exposes and rendering it inline. Mention banner, bio, follower counts, joined dates, and the "+more fields" expansion. This section should make the profile card feature feel intentional.

### Security

Sections:

- Public data only — no hacking, no breaching, no unauthorized access.
- Full audit trail — every search logged to history.
- Your data, your call — opt-out / removal request mention.

Keep the wording close to fingerprint.to's but don't claim things the personal version doesn't actually do yet. If something isn't implemented, phrase it as intended behavior rather than as a finished guarantee.

---

## Step 15 — Favicons

Use the Google favicon service for platform icons:

```
https://t2.gstatic.com/faviconV2?client=SOCIAL&type=FAVICON&fallback_opts=TYPE,SIZE,URL&url=<platform-url>
```

Build the platform URL from the `url_pattern` in the registry by substituting a sample identifier. That avoids maintaining a separate icon list.

Add a fallback in case the favicon service is slow or fails: a rounded badge with the platform name initial. That keeps cards looking complete even when an icon doesn't load.

Favicons appear in:

- The streaming panel.
- The profile cards.
- The table rows.
- The platform filter sidebar.

Use the same icon size and style in all four places. Consistency here matters more than the icon source.

---

## Step 16 — Responsive behavior

The dashboard should work on desktop and tablet at minimum.

- The search section should stay clean and centered on small screens.
- The platform filter sidebar should move above or below the results on narrow screens rather than squeezing beside them.
- Profile cards should reflow to a single column on small screens.
- The table view should scroll horizontally if needed rather than break.

Don't attempt to make everything perfect on every device for v1. Make the core layout not break, and make reading possible.

---

## Step 17 — Polish pass

After the dashboard is functional, do one deliberate polish pass:

- Check spacing consistency across sections.
- Check type scale consistency.
- Make sure the search section, results area, and static sections feel like one page.
- Verify hover/focus states on buttons, tabs, links, and inputs.
- Verify the streaming panel updates smoothly.
- Verify the profile card expand/collapse works.
- Verify the view toggle switches cleanly.
- Verify the history panel loads and re-running a history search works.
- Trim anything that doesn't earn its place.

This is the step that turns a working page into a professional one. Don't skip it.

---

## Step 18 — Smoke test

Before calling the UI done, run through this manually:

1. Load the dashboard.
2. Enter a known username.
3. Watch the streaming panel fill in as platforms complete.
4. Confirm hits appear in the main results panel.
5. Confirm the count + duration header updates.
6. Confirm the platform filter sidebar reflects hits.
7. Toggle between card and table view.
8. Expand a profile card's "+N more fields."
9. Check the history panel populated after the search.
10. Re-run a history search.
11. Try a username that returns no hits and confirm the empty state is clean.

If any of those feel broken or awkward, fix that before moving on.

---

## Out of scope for v1

These are real fingerprint.to features, but they are separate work:

- Email search
- Phone search
- Accounts and sign-in
- Token allowances and billing
- REST API endpoint
- Recursive discovery as an automated feature
- Export to JSON/CSV from the UI (the CLI already supports this; UI export is a bonus)
- Opt-out/removal workflow
- Full audit trail UI beyond recent search history

If any of those get added later, they should have their own plan. This doc is only about the dashboard UI.

---

## Order of execution

Recommended build order:

1. Project structure
2. Backend skeleton + SSE route
3. SQLite history
4. Base layout
5. Dashboard page shell
6. CSS foundation
7. Search UI
8. SSE client + live rendering
9. Platform filter sidebar
10. Profile card
11. Table view
12. Card/Table toggle
13. Search history panel
14. Static copy sections
15. Favicons
16. Responsive behavior
17. Polish pass
18. Smoke test

If a step turns out to depend on another, adjust locally. The point of listing them in order is to prevent building the polish before the foundation, or the card view before the SSE client, or the static sections before the page shell exists.

---

## Success condition

The dashboard is done when:

- You can search a username from the browser.
- Results stream in live.
- Hits render as profile cards and as a table.
- The platform filter works.
- The history panel shows recent searches.
- The page looks coherent, calm, and intentionally designed rather than assembled piecemeal.

That's the bar. Not "exactly like fingerprint.to in every detail," but "a real, usable dashboard that clearly recreates the fingerprint.to experience for personal use."


---

## Completed Implementation Summary (September 2026 — Session 4 Update)

All 18 steps from this plan are now fully implemented and live:
1. **App Shell & SaaS Sidebar**: Full-height sidebar layout with fingerprint.to branding, navigation links, tokens meter, and user profile card.
2. **Search Header**: Centered capsule with Username/Email/Phone pills, ⌘K shortcut, and search action.
3. **Overview Widgets**: 3-column layout (Col 1: Avatars + Emails, Col 2: Banners + Locations, Col 3: Handles + Names).
4. **Results Area**: 3-column responsive card grid matching fingerprint.to with uppercase headers, metrics, and expanders.
5. **Results Toolbar**: Live filter, filter badge, sort dropdown, segmented card/table view toggles, and JSON/CSV export menu.
6. **Dark Theme & Scrollbars**: Full dark mode with color-scheme: dark and custom WebKit translucent scrollbars across all containers.
7. **Info Sections**: 16px radius glassmorphic cards for "How it works", "Capabilities", and "Security".
8. **Live SSE Streaming & History**: Real-time EventSource streaming with SQLite persistent history.
