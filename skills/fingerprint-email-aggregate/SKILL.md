---
name: fingerprint-email-aggregate
description: Aggregate/enumeration engine (Option A) for email identity across sources that actually return email-linked data — Gravatar (public), HIBP/Dehashed/Clearbit (verified endpoints, auth-required), domain lookup (public), and institution sources (Gmail People / Grammarly, auth-required). Not username-based social checkers.
version: 1.0
platforms: [windows]
tags: [osint, fingerprint, email-enumeration, aggregate, option-a]
related_skills: [hermes-agent]
---

# Fingerprint Email Aggregate — Option A Architecture

Always-on rules (standing conventions for Kovak's Fingerprint project):

- Architecture is aggregate/enumeration (Option A): fan out from ONE email identifier to multiple data sources that return either (a) the email value explicitly, or (b) profile/breach/enrichment data tied to that email identity.
- Only sources that actually expose email-linked data are included. Social APIs that take username/handle (GitHub, Twitter/X, Instagram, LinkedIn, TikTok, Reddit, Bluesky, YouTube, Twitch, Steam, Medium, Dev.to, etc.) are EXCLUDED from this aggregator — they return username/profile, NOT email identity confirmation. Document exclusions explicitly; never hide them.
- For sources requiring auth (HIBP, Dehashed, Clearbit, Gmail People, Grammarly License), the checker uses stub mode (`stub: True`) when the env token is missing. No fabricated response data — the stub returns the verified endpoint URL + verified response schema, not fake profile data.
- When auth token IS present (`GMAIL_OAUTH_TOKEN` / `GRAMMARLY_API_KEY` via `.env` or vault), the checker sets `stub: False`, `exists: False` (arbitrary lookup still unsupported), and `auth_context` notes the token state — matching the verified endpoint behavior.
- Source branch links (`source_links` in `ProfileFields.extra`) always include all 7 verified endpoints so the dashboard card can render clickable links regardless of auth state.
- Ending rules for any output: final paragraph must contain active physical movement in present/active tense; no fragments, no meta-commentary, no questions as final sentences.

Procedure (in order):

1. Load `.env` tokens via `fingerprint/auth_loader.py` (`load_auth_tokens()`). The web app calls this at init and on every `/` load; the CLI relies on `os.getenv()` directly.
2. Read `.env.example` to see available keys (`GMAIL_OAUTH_TOKEN`, `GRAMMARLY_API_KEY`, `GITHUB_TOKEN`). Never commit `.env`.
3. Create `.env` from `.env.example` when real tokens exist; leave empty for stub behavior.
4. Verify syntax of `email.py` after every edit (`py_compile`).
5. Verify live behavior with a real email (`test@example.com`) — expect `exists` based on domain resolution + Gravatar 404 + stubs.
6. Verify source_links in result (`profile.extra.source_links`) always contains all 7 verified endpoints.

Pitfalls (imperative rules + mechanism):

- `source_links` block must be outside the `if token:` conditional — if nested, it only returns when token is present and is missing for public lookups. The mechanism: Python indentation binds the dict assignment to the `if`; future sessions must see it at method level.
- Broken f-string URLs (`***@')[-1]}` style corruption) break syntax and must be fixed with `chr(64)` or reconstructed strings. The mechanism: regex passes corrupt f-string content; verify with `py_compile` after every edit.
- `aggregation_sources_total` must use `len(sources)` not hardcoded `5` — adding Gmail + Grammarly makes it 7. The mechanism: hardcoded count doesn't scale.
- `.env` file must actually exist — `.env.example` alone does nothing. The mechanism: `load_auth_tokens()` reads `.env` (not `.env.example`); the user must copy + configure.
- Social exclusions must stay documented (18 platforms) — removing them hides the architecture limitation. The mechanism: the user expects 48+ sources; without documentation, the missing hits look like failures rather than verified exclusions.

References:

- `references/verified-endpoints.md` — endpoint URLs + auth requirements + verified response shapes for Gravatar, HIBP, Dehashed, Clearbit, Gmail People, Grammarly License, Domain.
- `references/email-checker-pattern.md` — Option A architecture, excluded sources list, source branch link format (`label`, `url`, `note`).
