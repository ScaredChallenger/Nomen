---
name: fingerprint-osint-email-aggregate
category: software-development
version: 1.0.0
description: Email aggregate probe pipeline (fingerprint.to-style). Aggregate checker (email.py) + Playwright sign-in differentials (email_probes/). Always-on: 7 sources including real Gravatar + Playwright Gmail differential + honest stubs; email query type routes to aggregate + 13 per-platform probes; never fabricate profile data for auth-required endpoints.
author: user (Kovak's session work: Session verification — live smoke test of email aggregate with Playwright gmail_register differential)
license: MIT
platforms: [linux, macos, windows]
---

# Fingerprint — Email Aggregate & Probe Pipeline

Class-level skill for the email-enumeration layer of the Fingerprint OSINT engine. Governs the aggregate checker (`email.py`), the Playwright sign-in probe (`email_probes/gmail.py`), the email query-type routing (`searcher.py`), and the `.aggregate-3col` card rendering (`app.js`).

Always-on principle: **honest stubs over fabricated hits**. The `gmail_people` (OAuth `people/me`) endpoint does not confirm arbitrary emails — it returns the authenticated user's contacts. When no real token is set, the stub returns `exists=False`. When a token IS set (e.g. `.env` `GMAIL_OAUTH_TOKEN=test_token_for_demo`), it flips `stub=False` but **still `exists=False`** — the endpoint does not support arbitrary lookup. Never invent profile fields for that source. The Playwright `gmail_register` differential (`email_probes/gmail.py`) provides a real account-existence signal independently.

References: see `references/email-aggregate-architecture.md` (design decision table: aggregate vs probe, what each source confirms), `references/playwright-gmail-probe.md` (detection stages + anti-bot guard), `references/aggregate-card-render.md` (3-col `.aggregate-3col` layout).

## Scope & When to Load

Use when working on any of:
- Email query pipeline (`searcher.py` `query_type="email"`)
- Aggregate checker (`fingerprint/checkers/email.py`)
- Playwright email probes (`email_probes/` — gmail differential, mailru, yandex, etc.)
- Dashboard card rendering for aggregate results (`.aggregate-3col`)
- Adding/removing aggregate sources without breaking `ProfileFields.extra` contract

## Procedure — Email Search End-to-End

### 1. Confirm environment (before any edit)
The project runs in its own Python environment (`F:\Claude Projects\Fingerprints`). Always verify import chain before assuming a wire works:
```python
from fingerprint.checkers.email import EmailChecker  # aggregate
from fingerprint.checkers.email_probes.gmail import GmailChecker  # Playwright probe
```
Both must import cleanly. If `ModuleNotFoundError` appears, the workspace is wrong or the module wasn't rebuilt (no `__init__.py` edit needed — `email_probes/__init__.py` imports all probes at load time).

### 2. Understand the two Gmail layers (do not confuse them)
- `SOURCE_GMAIL = "gmail_people"` (`email.py:57`): OAuth stub. `people.googleapis.com/v1/people/me`. Returns `exists=False` for arbitrary emails even with token (`email.py:382`: `"Still False: arbitrary email lookup is not supported even with token"`). Used ONLY for the reference-image architecture demonstration.
- `SOURCE_GMAIL_REGISTER = "gmail_register"` (`email.py:58`): Playwright sign-in differential from `email_probes/gmail.py`. Real account-existence signal.

These are separate aggregate sources; both appear in `per_source`. Never replace one with the other; never delete `gmail_people` without also removing its source link and `extra` reference (see Step 4).

### 3. Run a smoke test (interactive, not static assertions)
Always verify with a live server + real email identifier:
```bash
# Server (run separately; check 8123 responds 200 first)
python -m fingerprint.web.app --host 127.0.0.1 --port 8123

# Username default (Tier 1 + Tier 2; excludes query-specific email/phone checkers)
python -m fingerprint search probe --timeout 15

# Email — includes 13 per-platform probes + aggregate email card
python -m fingerprint search probe@example.com --query-type email --timeout 15
```
Expected email results for `probe@example.com`: aggregate card shows `exists=True` (Gravatar real endpoint hits), `gmail_register` returns `exists` based on Playwright sign-in flow (likely ambiguous = miss if botwall triggers; `stub=False`, `rate_limited` behavior applies), `gmail_people` returns `stub=True`, `exists=False`; `per_source` lists all 8 sources.

Never rely solely on `py_compile` or import checks. Always confirm `per_source` keys (`gmail_register`, `gmail_people`, `gravatar`, etc.) appear in the CLI result or the `.aggregate-3col` card's `extra` payload.

### 4. Wire changes without corrupting `ProfileFields.extra`
When adding/removing aggregate sources:
- Add/remove the `SOURCE_*` constant (`email.py` line ~57 region) and its fan-out entry (line ~104 region: `sources[self.SOURCE_...] = await self._check_...`).
- Update `profile.extra["per_source"]` via the `sources` dict — the card renderer (`app.js` `buildCard()` line ~352) reads `r.profile.extra.per_source` to apply `.aggregate-3col`. If `per_source` is missing or malformed, the card falls back to standard layout and the Email section may show empty rows.
- Update `bio` (`_build_aggregate_bio`, line 325) if summary text needs to reference new sources.
- Add/remove `source_links` entry in the result dict (`email.py` tail; keep `email` param in scope — the URL format strings use the searched email). If the floating source-links indentation is broken (the `source_links` block was moved during a prior edit), fix by placing the dict inside the method that has the `email` parameter in scope (e.g. `_check_grammarly_license` or as part of the result construction in `check()`), and verify `py_compile` after edit.

Pitfall: the `source_links` block references `email` (line ~499: `f"Domain ({email.split('@')[-1]})"`). The variable `email` only exists inside method scopes (`_check_gravatar`, `_check_grammarly_license`, `_check_gmail_register`, etc.). Placing `source_links` at class/module level without an `email` binding produces `NameError`. Always keep it inside the `check()` result construction or inside a method that receives `email` as parameter.

### 5. Aggregate result contract (what the card expects)
The aggregate result uses these fields (`email.py` lines 108-166):
- `exists`: bool (True if ANY source returned `exists=True`).
- `profile.username`: local part of email (`email.split("@")[0]`).
- `profile.display_name`: first `display_name` from any hit source (Gravatar, Gmail Playwright, etc.).
- `profile.bio`: composite hit/miss summary (`_build_aggregate_bio`).
- `profile.extra["per_source"]`: full source result dicts (each with `exists`, `stub`, `note`, `endpoint`, etc.).
- `profile.extra["hits"]`: list of source keys that returned `exists=True`.
- `profile.extra["misses"]`: list of source keys that returned `exists=False` or `None`.

The `app.js` `.aggregate-3col` card layout reads `per_source` to render the 3-section row: Profile Details | Banner (only if real banner_url) | Email Sources (with clickable `source_links`). If `per_source` is missing, the card renders as a standard single-column card and the Email section may appear empty.

## Pitfalls (imperative, with mechanism)

- **Don't replace `gmail_people` stub with Playwright `gmail_register` and forget the stub exists.** The two serve different purposes: `gmail_people` is the verified OAuth endpoint (`people.googleapis.com/v1/people/me`) that documents the reference-image Gmail card architecture; `gmail_register` is the live Playwright differential. Removing the stub hides the architectural note. Keep both; add new source keys rather than overwriting.
- **Always smoke the Email path with a real browser session (not just CLI table output).** The `.aggregate-3col` card rendering depends on `r.profile.extra.per_source` being present; CLI output does not confirm card layout. Confirm `searcher.py` passes `query_type="email"` (line 57-67) and the dashboard `app.js` tab handler (line 1353-1354) sends `type=email` to `/stream`.
- **Never invent profile fields for auth-required sources.** `gmail_people` (`email.py:343-395`) and `grammarly_license` (`email.py:397-447`) are stubs that document verified endpoints without returning fabricated data. When `GMAIL_OAUTH_TOKEN` or `GRAMMARLY_API_KEY` is present (`.env` or env), they flip `stub=False` but `exists` stays `False` (line 385, 440) because the endpoint doesn't support arbitrary lookup. Changing `exists` to `True` for arbitrary emails is fabrication.
- **Always clean scratch files (`_verify_email.py`, `email_smoke.json`, `.worktrees`) after smoke runs.** These are session artifacts, not durable project files — they don't belong in `.git` or in workspace persistence.
- **Always check `email.split('@')[-1]` URL format in `source_links` doesn't break when email is malformed.** The domain-part URL format (`f"https://{email.split('@')[-1]}"`) must have the `email` variable in scope; the floating `source_links` block at file tail was relocated incorrectly during the Gmail Playwright addition. Verify with `py_compile` after any edit in that region.

## References

- `references/email-aggregate-architecture.md` — Design decision: aggregate (Option A, expanded) vs single-source; which endpoints are verified real, which are stubs, exclusions documented.
- `references/playwright-gmail-probe.md` — Playwright `email_probes/gmail.py` detection stages (identifier page, next click, poll loop for Passwd/miss hints/anti-bot, ambiguous guard with `exists=None` and `rate_limited=True`).
- `references/aggregate-card-render.md` — `.aggregate-3col` 3-section card layout (Profile Details | Banner (only real `banner_url`) | Email Sources); `buildCard()` reads `per_source` + `source_links`.
- `references/searcher-query-type-routing.md` — `searcher.py` `query_type="email"` isolates to `EMAIL_PROBE_PLATFORM_IDS` (line 1068-1082 in registry) + aggregate `email` checker; default username excludes `email`/`phone` aggregate checkers.
