---
name: fingerprint-osint-email-aggregate
version: 1.0.0
---

# Aggregate Card Rendering Reference

`.aggregate-3col` card layout for email aggregate results (`app.js` `buildCard()` line ~352: detects `r.profile.extra.per_source`, applies `.aggregate-3col` CSS class).

## Card sections (3 columns)

- **Profile Details:** `display_name`, `username`, `bio` (from aggregate `profile` fields), `avatar_url` (Gravatar if hit), `profile_url`.
- **Banner:** ONLY renders if `r.profile.banner_url` exists (line ~360: checks `indexOf("http")` guard; never uses `avatar_url` as banner — fixed from previous avatar-as-banner bug).
- **Email Sources (aggregate):** renders from `profile.extra.per_source`. Each source is a row with source name, `exists`, `note`, and `source_links` URL (clickable endpoint link).

## Client-side contract (`app.js`)

- `isAggregateEmail = r.profile && r.profile.extra && r.profile.extra.per_source` (line 352).
- If `per_source` missing: card falls back to standard single-column layout.
- Source branch links (`extra.source_links`) render as `extra-row` links in the Email section; each link opens verified endpoint in new tab (`noopener`).
- `currentSource` guard (`try { ... } catch` at line 884-888) prevents `ReferenceError` on stream `done`/`error` events.
