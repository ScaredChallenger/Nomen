---
name: fingerprint-osint-email-aggregate
version: 1.0.0
---

# Email Aggregate Architecture Reference

Decision table for aggregate (Option A, expanded scope) vs single-probe.

## Source classification

| Source | Source ID | Type | Real / Stub | Confirms arbitrary email? | Auth required |
|---|---|---|---|---|---|
| Gravatar | `gravatar` | HTTP 200/404 (MD5 hash) | Real endpoint | Yes (public avatar lookup) | None |
| Gmail Playwright (sign-in differential) | `gmail_register` | Playwright browser render (`email_probes/gmail.py`) | Real (detects Passwd step / miss hint / botwall) | Yes (registration flow detects account existence) | Browser session only |
| Gmail / Google People | `gmail_people` | OAuth `GET people.googleapis.com/v1/people/me` | Verified endpoint — STUB for arbitrary lookup (`exists=False` always; returns auth'd user's contacts only) | No (only auth'd user profile) | OAuth (`userinfo.profile` + `userinfo.email`) |
| HaveIBeenPwned | `haveibeenpwned` | HTTP `haveibeenpwned.com/api/v3/breachedaccount/{email}` | Verified endpoint — STUB (requires `HIBP_API_KEY`) | Implicit (email in breach record) | `HIBP_API_KEY` |
| Dehashed | `dehashed` | HTTP POST `api.dehashed.com/search` | Verified endpoint — STUB (requires `X-API-Token`) | Yes (email-linked breach records) | API token |
| Clearbit | `clearbit` | HTTP POST `person.clearbit.com/v2/combined/find` | Verified endpoint — STUB (requires API token) | Yes (includes `person.email.value` in response) | API token |
| Domain from email | `domain_from_email` | HTTP HEAD `https://{domain}` | Real (confirms domain resolves, not specific mailbox) | Partial (domain registration only) | None |
| Grammarly License | `grammarly_license` | HTTP `api.grammarly.com/ecosystem/api/v1/users` | Verified endpoint — STUB (institution token; `exists=False` for arbitrary lookup) | No (institution members only) | `GRAMMARLY_API_KEY` |

Excluded (documented, not hidden): 18 social APIs (`github`, `twitter`, `instagram`, `linkedin`, `tiktok`, `reddit`, `bluesky`, `youtube`, `twitch`, `steam`, `medium`, `devto`, `behance`, `dribbble`, `artstation`, `deviantart`, `substack`, `hashnode`, `goodreads`). Their public APIs take username/handle, not email — documented in `email.py:61-66` (`EXCLUDED_SOCIAL`) and `email.py:124` (`excluded_reason`).

## Aggregate decision

`exists = bool(hits)` (line 109 of `email.py`). A single source returning `True` (e.g. Gravatar 200, Playwright Gmail `Passwd` step, domain resolves) makes the aggregate card show a hit. The card (`.aggregate-3col` in `app.js`) renders from `profile.extra["per_source"]`, `hits`, `misses`, and `extra["source_links"]`.

## Source links format

Each entry in `extra["source_links"]` is a dict: `{"label": str, "url": str, "note": str}`. Clickable source branch links render in the Email card from these. The `email` parameter is available inside the `_check_grammarly_license()` scope (used for Gravatar URL format); if the floating source-links block was relocated incorrectly, verify `email.split('@')[-1]` and MD5 hash expressions have the `email` variable in scope.
