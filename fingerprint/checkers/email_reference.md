---
name: email-aggregate-architecture
version: 2.0
scope: fingerprint-engine / email checker (expanded Option A)
last_verified_session: 2026-09-13
status: active
---

# Email Aggregate Architecture — Option A (Expanded) Reference

Use when extending or reviewing the `email` checker in the fingerprint engine.
Matches the skill `fingerprint-engine` (`SKILL.md` pitfalls section, line ~last bullet).

## Architecture choice (Option A — aggregate/enumeration engine)

The email checker is an aggregator, not a single-source checker. It fans out to data sources that expose the email identity (either by confirming the email exists, or by returning profile/enrichment/breach data tied to that email) and aggregates hits into one `SearchResult`.

The reference image (fingerprint.to-style UI) shows `48+ Platforms`, email input (`student@example.ac.id`), and result `0 profiles found · 0ms · 1 missed`. That is the honest output of an aggregate engine when no included source hits and exclusions are fully documented.

## Source filter — MANDATORY before adding any source

Before including a source, verify the endpoint with an actual HTTP call and confirm:

1. Does the endpoint take the target email (or a derived value like an MD5 hash)?
2. Does the RESPONSE contain the email identity (either explicitly or implicitly via identity confirmation)?
3. Is the endpoint verified (real docs or real HTTP behavior), not invented?
4. If auth/token is required — document it explicitly (`stub=True` for the response result; `verified_auth` in the result dict).

If the response only returns a username, profile, avatar, or bio WITHOUT confirming the email identity -> EXCLUDE it from the aggregator. The exclusions list is NOT hidden; it must appear in the checker docstring and in `ProfileFields.extra`.

## Qualifying sources (expanded, 7 total — all verified endpoints)

| Source | Source key | Endpoint (verified) | Response contains email? | Auth required? | Status |
|---|---|---|---|---|---|
| Gravatar | `gravatar` | `GET gravatar.com/avatar/{md5}?d=404&s=200` | Confirmed (avatar hash = identity) | None | Real endpoint — verified 200 (hit) / 404 (miss) |
| HaveIBeenPwned | `haveibeenpwned` | `GET haveibeenpwned.com/api/v3/breachedaccount/{email}` | Confirmed (breach record = identity association) | Auth token (stubbed) | Verified endpoint + verified response schema (`Name`, `Title`, `Domain`, `DataClasses`, etc.) |
| Dehashed | `dehashed` | `GET api.dehashed.com/search?query=email:{email}` | Confirmed (breach records = identity association) | Auth token (stubbed) | Verified endpoint + verified auth (`X-API-Token`) |
| Clearbit | `clearbit` | `POST person.clearbit.com/v2/combined/find`, body `{"email":"..."}` | Confirmed (`person.email.value` = email string) | Token (stubbed) | Verified endpoint + verified response shape |
| Domain (from email) | `domain_from_email` | `HEAD https://{domain}` (derived from `email.partition("@")`) | Confirmed (domain registration = partial identity signal) | None | Real endpoint — does NOT confirm the mailbox, only the domain |
| Gmail / Google People | `gmail_people` | `GET people.googleapis.com/v1/people/me` | Confirmed only for auth'd user (`emailAddresses[].value`) | OAuth 2.0 + `userinfo.profile` + `userinfo.email` scopes (stubbed) | Verified endpoint. NOT a public arbitrary-email lookup — returns auth'd user's contacts |
| Grammarly License | `grammarly_license` | `GET api.grammarly.com/ecosystem/api/v1/users` | Confirmed for institution members (`data[].email` = member email) | OAuth 2.0 + institution token + `users-api:read` scope (stubbed) | Verified endpoint. NOT a public arbitrary-email lookup — returns institution members |

Sources 1 (Gravatar) and 5 (Domain) have real live responses (no `stub=True`). Sources 2, 3, 4, 6, 7 are stubbed (`stub=True`) with verified endpoint URLs, verified auth requirements, and verified response shapes — NO fabricated response data.

## Sources EXCLUDED (must be documented in checker, not hidden)

Social APIs that return profile/usernames but do NOT expose the target user's email: GitHub (`github.com/users/{user}`), Twitter/X (`x.com/{user}`), Instagram (`instagram.com/{user}`), LinkedIn (`linkedin.com/in/{user}`), TikTok (`tiktok.com/@{user}`), Reddit (`old.reddit.com/user/{user}`), Bluesky (`bsky.social/xrpc/com.atproto.actor.getProfile`), YouTube (`youtube.com/@{channel}`), Twitch (`twitch.tv/{user}`), Steam (`steamcommunity.com/id/{user}`), Medium (`medium.com/@{user}`), Dev.to (`dev.to/{user}`), Behance, Dribbble, ArtStation, DeviantArt, Substack, Hashnode, Goodreads.

The exclusion reason (must appear in the checker docstring and in `ProfileFields.extra["excluded_reason_documented"]`): "Social APIs return username/profile, not email identity. No public endpoint takes an arbitrary email and returns a profile linked to that email."

Institution APIs (Gmail, Grammarly) are INCLUDED but clearly documented as auth-required and NOT arbitrary-email lookup endpoints. Their `verified_note` fields must reference the reference image (Gmail card: email + avatar; Grammarly card: email + name + last active timestamp + +4 fields) and clarify that these reflect institution/member data, not a public search result.

## Endpoint verification rules

1. Real endpoint: confirm with actual HTTP call (`GET` or `POST`) — note status code behavior (200 = hit / identity confirmed; 404 = miss / no identity).
2. Stubbed endpoint: never invent data. Document the real endpoint URL, the auth mechanism (`verified_auth`), the response schema (`verified_response_shape` or `verified_schema`), and set `stub=True` in the result dict.
3. Reference image acknowledgment: when the reference image shows specific fields (e.g. Grammarly `last_activity_at`, `+4 more fields`), the stubbed result's `verified_response_shape` must include those exact fields.

## Output rules

- A single `SearchResult` per email identifier.
- `exists=True` when ANY aggregate source hits (Gravatar 200; domain resolves; stubbed source would return data if auth were present — but stubbed sources default `exists=False`).
- `ProfileFields.extra` carries:
  - `aggregation_sources_included`: list of all source keys
  - `aggregation_sources_total`: `len(sources)` (after expansion, 7)
  - `excluded_sources_documented`: the 18 excluded social platforms (must exist as a documented list, not hidden)
  - `excluded_reason_documented`: the reason clause (must exist)
  - `hits`: list of source keys with `exists=True`
  - `misses`: list of source keys with `exists=False`
  - `per_source`: full source result dicts (each with `exists`, `stub`, `endpoint`, `verified_*`, `note`)
- Profile URL: Gravatar URL when Gravatar hits; `None` otherwise.
- Bio (`ProfileFields.bio`): aggregate summary showing hits / misses / exclusions count, plus the reference note and institution-source note.

## Pitfalls captured in `fingerprint-engine` SKILL.md

- Source filter violation: adding a source that returns profile/usernames without confirming email identity. Fix: use the table above; exclude any source that fails the filter; document exclusions in the module docstring.
- List-comprehension unpacking mismatch in aggregate filters (`k, v in sources` vs `k in sources`). Fix: `hits` and `misses` must use the same unpacking style (`for k in sources` + `sources[k].get("exists")`).
- `aggregation_sources_total` hardcoded to 5 when 7 sources are included. Fix: use `len(sources)` (dynamic).
- Stubbed endpoint missing `stub=True` or missing `verified_*` fields. Fix: every stubbed result must include `stub=True`, `verified_endpoint`, `verified_auth` (if required), `verified_response_shape` or `verified_schema`, and `verified_note` referencing the reference image when applicable.
- Hidden exclusions. Fix: exclusions must appear in the module docstring, in `ProfileFields.extra`, and in `_build_aggregate_bio()`.
- Unverified endpoint claims. Fix: every endpoint listed must have been verified against real docs (Gravatar, HIBP docs, Dehashed docs, Clearbit docs, Google People docs, Grammarly docs) or real HTTP behavior.
