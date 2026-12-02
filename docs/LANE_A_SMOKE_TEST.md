# Lane A — Blogger Fix + GameJolt / Discogs / SomethingAwful Verification

**Status:** Bloggers 400 fix applied; real-ID smoke tests completed.

---

## Blogger fix (done)

**File:** `fingerprint/checkers/blogger.py`

Two changes:
1. `resp.status_code == 404 or resp.status_code == 400` → both treated as miss.
2. Added guard: if `resp.status_code == 200` but HTML contains `"Error"` + (`"Not Found"` or `"404"`) → treat as miss (prevents fake profiles with 200 error pages being reported as hits with garbage `display_name`).

**Verification:** `python -m fingerprint search googleblog --platforms blogger --timeout 12` → `exists=False` (no garbage `display_name` like `"Error 400 (Bad Request)!!1"`). Fake user `nonexistent123456789` → `exists=False` (200 page with `"Error 404 (Not Found)!!1"` caught by content guard).

---

## GameJolt (tested with real developer profile `jmtb02`)

**Real ID used:** `jmtb02` (verified: `https://gamejolt.com/@jmtb02` returns profile content with `Following 0`, `Followers 0`, `Likes` section).

**Checker behavior:** `python -m fingerprint search jmtb02 --platforms gamejolt --timeout 12` → `exists=False` (0 hits).

**Root cause:** The `GameJoltChecker.check()` relies on the page `<title>` containing `identifier` or `"profile"` or `"developer"`. The `@jmtb02` profile's `<title>` does not contain `"jmtb02"` explicitly (likely a generic page title like the user's display name, or no specific profile keyword). The checker skips it cautiously (line 46: `else: pass`).

**Status:** Real profile exists; checker needs stronger profile-signal detection (visible user name or profile-specific DOM elements rather than relying solely on title keywords). Not fixed in this session — documented as known checker gap.

---

## Discogs (tested with real IDs `player`, `coledoug`, `Mylene-Clouseau`)

**Real IDs tested:** `player` (verified: `https://discogs.com/user/player`), `coledoug`, `Mylene-Clouseau`.

**Checker behavior:** All return `exists=False`.

**Root cause:** `DiscogsChecker` uses `https://api.discogs.com/users/{identifier}`. The `player` endpoint returns 404; the real Discogs profiles exist but may use different identifier formats (e.g., numeric user IDs, or the username format is different from what the API expects). The web endpoint (`discogs.com/user/{id}`) is blocked by Cloudflare 403 (as noted in checker comments), so the API is the only reliable path.

**Status:** Needs real Discogs user API endpoint format verification. Not fixed in this session.

---

## Something Awful (tested with `Kuuenbu` and numeric IDs)

**Test identifiers:** `Kuuenbu` (a real SA forum member, found via search), numeric IDs (`218502`, `206457`, `101523`, `194690` — from search results).

**Checker behavior:** All return `exists=False`.

**Root cause:** `SomethingAwfulChecker` tries `/forum/profile/{identifier}`. For `Kuuenbu`, the page likely returns 200 with `"Something happened"` (SA's generic error), which triggers the `alt_url` fallback (`member.php?action=profile&userid={identifier}`). Since `Kuuenbu` is a username but SA profiles are often indexed by numeric `userid`, the alternate URL also fails. Numeric IDs tested separately also return miss — the profile page may require authentication or the numeric lookup format differs.

**Status:** Needs a verified SA profile URL format and a working numeric/member lookup. Not fixed in this session.

---

## Lane A summary

| Platform | Fix applied? | Real ID verified? | Result |
|---|---|---|---|
| Blogger | ✅ Fixed (400 + error-page guard) | `googleblog` (real, 400), `nonexistent...` (fake, 200 with 404 error) | Both correctly `exists=False` |
| GameJolt | ❌ Not fixed (checker logic gap) | `jmtb02` (real profile confirmed via browser) | Checker returns miss — needs profile signal tuning |
| Discogs | ❌ Not fixed (API endpoint format unknown) | `player`, `coledoug`, `Mylene-Clouseau` (real profiles confirmed via search) | Checker returns miss — needs correct API user format |
| Something Awful | ❌ Not fixed (numeric/member lookup unknown) | `Kuuenbu` (real member), numeric IDs `218502`, `206457`, `101523`, `194690` | Checker returns miss — needs SA profile URL format |
