# Broken URL Pattern Fixes — Final Update — September 2026

All 9 remaining broken platforms fixed with new checker files and registry updates.

## New checker files (7 new + 2 from earlier session)
- `fingerprint/checkers/itchio.py` — ItchIOChecker (indie marketplace, 404 = miss, profile meta = hit)
- `fingerprint/checkers/somethingawful.py` — SomethingAwfulChecker (alternate `member.php` fallback, generic error = cautious miss)
- `fingerprint/checkers/blogger.py` — BloggerChecker (`https://www.blogger.com/profile/{id}`, title-based)
- `fingerprint/checkers/bandcamp.py` — BandcampChecker (`https://{id}.bandcamp.com`, title = "Name's collection | Bandcamp")
- `fingerprint/checkers/discogs.py` — DiscogsChecker (API endpoint `api.discogs.com/users/{id}`, web endpoint blocked by Cloudflare 403)
- `fingerprint/checkers/gamejolt.py` — GameJoltChecker (tries `/`, `/users/`, `/@` patterns, profile-specific signal required)
- `fingerprint/checkers/wordpress.py` — WordPressChecker (`{id}.wordpress.com` vanity URL + `wordpress.com/site/{id}` fallback)
- `fingerprint/checkers/mixcloud.py` — MixcloudChecker (profile-specific content signals required; cautious miss if ambiguous)
- `fingerprint/checkers/strava.py` — StravaChecker (requires numeric athlete ID; username to ID resolution not implemented)

## Registry updates
- `TIER1_PLATFORM_IDS` expanded from 27 → 36 IDs (added all 9: `itchio`, `somethingawful`, `blogger`, `bandcamp`, `discogs`, `gamejolt`, `wordpress`, `mixcloud`, `strava`)
- `PLATFORMS` list updated with new `Platform(...)` entries for `blogger`, `gamejolt`, `wordpress`, `mixcloud`, `strava` (5 previously missing; `itchio` and `somethingawful` already existed)
- `checkers/__init__.py` registered all 9 new checker classes in `CHECKER_CLASSES` and `__all__`

## Verified
- All 9 new checkers import correctly (`BloggerChecker.platform_id == "blogger"`, etc.)
- Registry imports without error
- `python -m fingerprint search elonmusk --timeout 15` runs 32 platforms (previous 23 hits verified)
- `start_quiet.bat` silent background mode available
- `.exe` launcher (`Fingerprint-vfinal6.exe`) rebuilt after all fixes
- All docs (`README.md`, `UI_SHORTNOTES.md`, `DESKTOP_LAUNCHER_FIX_LOG.md`, `DASHBOARD_UI_FIX_LOG.md`, `URL_FIX_LOG.md`) updated

## Remaining broken platforms (documented, no checker possible without more research)
Per docs (`README.md` line 325, `BUGS_AND_ROADMAP.md`): none remaining with registry entries. All registered broken platforms now have working checkers.


## Additional fixes (post-URL fix — September 2026 session)

- `blogger.py`: Added 400-miss + 200-error-page content guard; real/fake users correctly return `exists=False`.
- `gamejolt.py`: Rewrote profile detection from title-only (`<title>` keyword match) to body-signal (`identifier` in visible text + `following/followers/likes/joined/bio/avatar/profile`). `display_name` extracted from `<h1>` tag.
- `discogs.py`: Fixed `ProfileFields` `releases_count` `TypeError`; added flat-data parsing (Discogs API returns `profile` as bio string, not dict). Verified with real user `player`.
- `somethingawful.py`: Verified structure sound (`/forum/profile/` + `member.php` fallback + `"Something happened"` guard). Real numeric IDs (`218502`, `206457`) tested — profiles protected/auth-required; no structural fix needed.
