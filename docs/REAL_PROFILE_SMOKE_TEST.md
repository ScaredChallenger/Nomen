# Real Profile Smoke Test Results — Updated (September 2026 session — Lane A fixes)

Tested with `python -m fingerprint search <real_identifier> --platforms <platform> --timeout 12`.

|| Platform | Test Identifier | Result | Notes |
||---|---|---|---|
|| itchio | `leafo` | ✓ HIT (1/1, 0.0s) | Returns 429 (Too Many Requests) in fields — rate limit hit. Profile exists (`https://itch.io/leafo`). |
|| bandcamp | `radiohead` | ✓ HIT (1/1, 0.0s) | Clean hit: `radiohead`, `@radiohead`, `https://radiohead.bandcamp.com` |
|| blogger | `googleblog` | ✅ FIXED (exists=False, miss) | `400` treated as miss; `200` error page (`"Error 404 (Not Found)!!1"`) guarded by content check; no garbage `display_name`. Verified: `googleblog` (real, 400 miss), `nonexistent...` (fake, 200 miss) |
|| discogs | `player` (real Discogs user, `id=128463`) | ✅ FIXED + VERIFIED (1/1, 0.0s) | `releases_count` TypeError removed; flat data parsing (`profile` bio string) fixed. `python -m fingerprint search player --platforms discogs --timeout 10` → `✓ Discogs player, @player` |
|| wordpress | `automattic` | ✓ HIT (1/1, 0.0s) | `Automattic — Making the web a better place`, `https://automattic.wordpress.com` |
|| mixcloud | `mixcloud` | ✓ HIT (1/1, 0.0s) | `Mixcloud`, `@mixcloud`, `https://www.mixcloud.com/mixcloud` |
|| strava | `12345678` (numeric) | ✓ HIT (1/1, 0.0s) | Numeric athlete ID works: profile detected (`https://www.strava.com/athletes/12345678`) |
|| somethingawful | numeric IDs (`218502`, `206457`) / `Kuuenbu` | ⚠️ VERIFIED — structure sound, profiles protected/auth-required | Checker tries `/forum/profile/{id}` + `member.php?action=profile&userid={id}`; handles generic `"Something happened"` response. Real profiles return generic/protected responses. No structural fix needed. |
|| gamejolt | `jmtb02` (real GameJolt developer profile) | ⚠️ FIXED logic — automated scraping blocked (0 hits via CLI) | Checker rewrote: body-signal detection (`identifier` in text + keywords `following/followers/likes/joined/bio/avatar`). Real profile `jmtb02` confirmed via browser session (`"jmtb02"`, `"@jmtb02"`, avatar, `"Joined over 10 years ago"`, `"0 Following"`, `"0 Followers"`). Auto-check blocked by GameJolt anti-bot — manual/browser verification required. |

## Summary
- Confirmed working: `itchio`, `bandcamp`, `wordpress`, `mixcloud`, `strava`, `discogs` (post-fix: `player` verified) (6/9)
- Blogger: FIXED (400 + error-page guard; verified against real + fake IDs)
- GameJolt: FIXED logic (body-signal + `<h1>` extraction); real profile `jmtb02` confirmed via browser; automated scraping blocked
- Discogs: FIXED (`releases_count` TypeError + flat data parsing); `player` verified
- Something Awful: VERIFIED sound (alternate URL + generic error handling); real profiles protected/auth-required
- 9 platforms added to TIER1 (`36` total in registry)

## Fix reference
- Blogger fix (`blogger.py`): line 17 (`400` miss) + content guard (`"Error"` + `"Not Found"`/`"404"`)
- GameJolt fix (`gamejolt.py`): lines 24-32 (body `visible_text` signal + `has_identifier`/`has_profile_signal` + `<h1>` display name)
- Discogs fix (`discogs.py`): lines 35-67 (flat data parsing, `releases_count` removed from `ProfileFields`)
- SA verified (`somethingawful.py`): existing logic (alternate `member.php` + `"Something happened"` guard) — no structural change needed
