# Fingerprint Dashboard UI — setup shortcuts

This note captures how the desktop launch icons are wired so it doesn't get lost.

## What was set up

Two Windows shortcuts launch the Fingerprint dashboard:

- Desktop: `C:\Users\rizki\Desktop\Fingerprint.lnk`
- Project folder: `F:\Claude Projects\Fingerprints\Fingerprint Launcher.lnk`

Both shortcuts run:
- Target: `F:\Claude Projects\Fingerprints\start_fingerprint.vbs` (VBScript stub)
- Arguments: (none)
- Working directory: `F:\Claude Projects\Fingerprints`
- Icon: `F:\Claude Projects\Fingerprints\App Icon.ico` (re-generated as ICO)

The VBScript silently launches `pythonw.exe` with `fingerprint\launcher.py` — no console window appears. The launcher (`fingerprint\launcher.py`) is a customtkinter app that starts/stops the web dashboard and shows live status, port, URL, and uptime. It auto-hides any console window it detects on startup.

For a direct launch without the control window, use `launch_fingerprint.bat` in the project folder — it starts the FastAPI dashboard on port 8123 without the launcher window.

## Favicon files

Two favicon files were generated into the static folder:

- `fingerprint\web\static\favicon.ico` — multi-size icon (16/32/48/64/128), used by the browser tab
- `fingerprint\web\static\favicon-128.png` — source PNG

Both were generated from `fingerprint\setup_shortcut.py`'s built-in icon generator, since the custom `App Icon.png` is a PNG and not ICO-ready in all contexts. If `App Icon.png` should become the browser favicon too, it will need to be converted to `.ico` first.

## How to update icons / shortcuts

Run:

```
python -m fingerprint.setup_shortcut "F:\Claude Projects\Fingerprints\App Icon.png"
```

That regenerates shortcuts using the given icon file. It accepts any PNG/JPG/BMP/GIF and converts to PNG for the shortcut icon.

## Notes

- The desktop launcher window embeds a small generated fingerprint icon (not `App Icon.png`). That's the live app icon, separate from the shortcut icon.
- The batch file `launch_fingerprint.bat` starts the dashboard directly without the launcher window, on port 8123 by default.
- `.exe` launcher (`Fingerprint-vfinal4.exe`) rebuilt Sep 2026: button visible in card, subtitle overlap fixed, diagnostic label (`_lbl_diag`) visible, server errors captured to `launcher_errors.log`. See `DESKTOP_LAUNCHER_FIX_LOG.md`.
- Background launch: `start_quiet.bat` (silent, no window) and `launcher.py --background` (detached server) available


## Session updates (Sessions 1 - 4)
- **Session 1 (Lane B + A)**: Dashboard smoke test completed (`DASHBOARD_SMOKE_TEST.md`): interactive features verified (stream, cards, filter, profile links, history). `app.js`: `data-query` chip read + `currentSource` close guard fixed. Lane A checker fixes: Blogger (400 guard), GameJolt (body-signal), Discogs (`releases_count` removed + flat parsing), SA (verified sound). Port aligned to 8123 (`launcher.py`, `.bat`, `app.py`, `start_quiet.bat`).
- **Session 2 (Bug Fixes)**: Resolved syntax error in `app.js` (stray premature IIFE close) which restored all button functionality. Fixed dark mode top-bar white background using `!important` specificity overrides on `.dark .topnav`.
- **Session 3 (Results Overhaul)**: Modernized results toolbar with live search filtering, filters badge, sort dropdown, and view toggles. Added overview widgets (avatars, banners, locations, handles, names). Fixed avatar-as-banner bug and eliminated glued field text.
- **Session 4 (Picture 2 SaaS Redesign & Dark Scrollbars)**:
  - Transformed layout to full-height SaaS app shell with fixed left sidebar matching `fingerprint.to` (brand logo, navigation links, `TOKENS 25/100` meter, user profile card).
  - Centered search capsule with `[ Username | Email | Phone ]` pill selector, keyboard shortcut `⌘K`, and blue `Search ⏎` button.
  - Implemented 3-column overview widgets (Col 1: Avatars + Emails, Col 2: Banners + Locations, Col 3: Usernames + Names) and 3-column results cards grid matching Picture 2.
  - Added email extraction via regex to auto-populate the Emails widget from bios and raw data.
  - Fixed bright white scrollbars across Windows Chromium/Firefox via `color-scheme: dark` and custom WebKit translucent scrollbar styling.
  - Modernized info section cards with smooth 16px radius and glassmorphism (eliminating jagged harsh boxes).
  - Asset cache version bumped to `?v=8`.
