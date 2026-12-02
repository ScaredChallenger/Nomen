# Email Checker Pattern — Option A Aggregate

Always-on rules:
- 7 included sources (see `verified-endpoints.md`): Gravatar, HIBP, Dehashed, Clearbit, Domain, Gmail People, Grammarly License.
- 18 excluded social APIs (documented in `SKILL.md`) — their public endpoints take username/handle, not email.
- `source_links` must be present in `ProfileFields.extra` for every result (with/without auth token) — renders as clickable branch links in the card.
- `.env` (not `.env.example`) provides `GMAIL_OAUTH_TOKEN` and `GRAMMARLY_API_KEY`. `.env.example` is the template; `.env` is the live config.
- `stub: False` when token present; `stub: True` when missing. No fabricated data in either case.

Pitfalls:
- `source_links` nested inside `if token:` = missing for public lookups. Must be at method level.
- Broken f-string URLs (regex-pass corruption like `***@')[-1]}`) break syntax — use `chr(64)` or reconstructed strings.
- Hardcoded `aggregation_sources_total: 5` doesn't scale to 7 sources — use `len(sources)`.
