# Email probes — live status, 2026-11

Method: each candidate endpoint was called with a **known-taken** address (`test@example.com`)
and a **known-free** control (`zzq9...@gmail.com`), and only endpoints whose two answers
differed were kept. A probe that answers identically for both is a liar and does not ship.

## Live (8)

| id | endpoint | taken signal | free signal |
|---|---|---|---|
| `microsoft` | autodiscover / account lookup | needs auth challenge | no account |
| `spotify` | `spclient.wg.spotify.com/signup/public/v1/account?validate=1` | `status: 20` | `status: 1` |
| `adobe` | `auth.services.adobe.com/signin/v1/authenticationstate` + `/signin/v2/challenges` | challenge/error state for a real account | `errorCode` on step 1 |
| `duolingo` | users-by-email lookup | profile payload | no user |
| `mailru` | `account.mail.ru` user/exists API | `exists: true` | `exists: false` |
| `twitter_email` | `api.twitter.com/i/users/email_available.json` | `taken: true` | `taken: false` |
| `lastpass` | `lastpass.com/create_account.php?check=avail` | body `no` | body `ok` |
| `freelancer` | `freelancer.com/api/users/0.1/users/check` | `409 EMAIL_TAKEN` | `200 success` |

Verified end to end 2026-11-30: `test@example.com` → 5-7 hits of 9 cards (adobe and mailru
are intermittent, see below); random gmail control → 0 hits, twice.

## Retired (10) — endpoint dead or bot-walled, removal beats lying

| id | why |
|---|---|
| `gmail` | `mail.google.com/mail/gxlu` returns 204 with no cookie; signup lookup needs JS + trusted IP |
| `github_email` | `/join` is 403 to any non-browser (bot wall); `signup_check` 422s without a valid token |
| `pinterest` | `EmailExistsResource` answers 403 "Invalid Resource Request" on both resource paths, needs app-state token |
| `patreon_email` | `/api/email/available` and `/api/email_available` both 404 (JSON:API surface removed) |
| `docker` | `hub.docker.com/v2/users/signup/` 404, `/v2/users/register/` 405 — signup API withdrawn |
| `strava_email` | Next.js register page no longer emits a CSRF meta tag, so `athletes/email_unique` cannot be signed |
| `instagram_email` | `web_create_ajax/attempt` retired; the page renders a JS app with a rotating `x-ig-app-id` |
| `facebook_email` | `login/identify` 400 without a session; the emailsignup endpoint is gone |
| `eventbrite` | sign-in page no longer sets `csrftoken`, so `api/v3/users/lookup` cannot be called |
| `yandex` | `registration-validations/email-available` 404 on both `.com` and `.ru` |

## Known flakiness

- `adobe`: the auth-state endpoint intermittently answers with an unparseable body (bot shaping).
  The probe retries once, then reports "ambiguous" rather than guessing.
- `mailru`: occasionally returns a non-JSON body; reported as ambiguous.

Ambiguity is surfaced as an error on the card, never as a silent miss. That is deliberate: an
honest "couldn't tell" is usable, a wrong "not registered" is not.

## Dashboard dispatch bug (fixed)

`app.js` read `document.querySelector(".tab.active")` while the mode pills are
`.tab-pill.active`, so `currentType` was always `null` → every dashboard search went out as
`type=username`. Email and phone results were only ever reproducible with `curl /stream`
directly. Fixed to read `.tab-pill.active` first.

## Reproducing the audit

Battery scripts live outside the repo (operator scratch):
`email_endpoints_probe.py` (the 10 retired endpoints, taken/free for each),
`email_probes_v2.py` (replacement candidates), `email_probes_v3.py` (revival attempts).
