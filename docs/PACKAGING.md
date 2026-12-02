# Packaging — no .exe, standard Python distribution

The old `dist/Fingerprint.exe` (32 MB, September build) is stale and predates the Nomen rebrand.
For a GitHub repo the right packaging is standard Python, not a binary: unsigned PyInstaller
executables trip antivirus, are Windows-only, bloat the repo and go stale the moment the code
moves. `dist/` and `build/` are git-ignored.

## What ships

| File | Purpose |
|---|---|
| `pyproject.toml` | package metadata, pinned deps, console scripts, extras |
| `requirements.txt` | core deps for a plain `pip install -r` |
| `run.bat` / `run.sh` | one-double-click dashboard launcher, portable (no hardcoded paths), checks python + deps first |
| `.gitignore` | keeps `data/`, `*.db`, `.env`, `build/`, `dist/`, caches out of the repo |

## Console commands (after `pip install -e .`)

| Command | Runs |
|---|---|
| `nomen-web` | the dashboard (`fingerprint.web.app:main`), `--host`/`--port`/`--debug` |
| `nomen` | resolver + watchlist CLI (`fingerprint.nomen_cli:main`) |
| `nomen-cli` | the older search CLI (`fingerprint.cli:main`) |
| `nomen-mcp` | stdio MCP server (`fingerprint.mcp_server:main`) |

## Extras

- `.[js]` — playwright for Tier 2 JS platforms (Instagram/TikTok/LinkedIn/Facebook)
- `.[whois]` — python-whois for richer domain WHOIS (built-in port-43 WHOIS works without it)
- `.[desktop]` — customtkinter/winshell/pillow for the Windows desktop launcher

## Verified

- `pip install -e .` succeeds; `importlib.metadata` reports `nomen 0.2.0`.
- `nomen --help`, `nomen-web --help`, `nomen-mcp` all respond.
- `nomen-web --host 127.0.0.1 --port 8199` serves HTTP 200 on `/` and `/api/scheduler`.
- `run.sh` dep guard: on an interpreter without fastapi it prints
  `Dependencies missing. Run: pip install -r requirements.txt` instead of a stack trace.
- `run.bat`/`run.sh` contain no machine-specific paths (the old `start_dashboard.bat` /
  `start_quiet.bat` pointed at `C:\Users\rizki\...` and stay personal, not for the repo).


## Desktop app mode (2026-12-02)

Two ways to give non-technical users an application experience:

1. **`nomen_app.pyw`** (repo root, for people with Python): starts uvicorn on the first free
   port from 8123, waits for readiness, then opens the dashboard inside a pywebview window
   (Edge WebView2 on Windows 10/11). Closing the window stops the server. Without pywebview it
   opens the default browser with a background server instead. Double-click in Explorer, or
   `pip install -e ".[app]"` and `python nomen_app.pyw`.
2. **`Nomen.exe`** (PyInstaller onefile, no console): the same launcher bundled with the app,
   templates and static assets. `py -3.12 -m PyInstaller --onefile --noconsole --name Nomen
   --add-data "fingerprint/web/templates;fingerprint/web/templates" --add-data
   "fingerprint/web/static;fingerprint/web/static" --collect-submodules uvicorn
   --collect-submodules sse_starlette nomen_app.pyw`. 71 MB. Live data lands in `data/` next
   to the executable (the launcher chdir's to the exe directory when frozen). Distribute via
   GitHub Releases, not the repo (`dist/` is git-ignored).

`app.py` now anchors `APP_DIR` to `sys._MEIPASS/fingerprint/web` when frozen so templates and
static resolve in the one-file build.

## Verified

- `py -3.12 nomen_app.pyw`: server reachable, window opened (8123 was busy from a previous
  server, so it correctly took the next free port).
- `Nomen.exe`: bound 8123, HTTP 200 on `/`, `/api/scheduler` responds, `data/` created next to
  the exe (cleaned after the test).


## Public-release layout (2026-12-02)

Repository reorganised for open-sourcing. Machine-specific files moved to `_personal/`
(git-ignored): the old `start_dashboard.bat` / `start_quiet.bat` / `restart_server.bat` /
`launch_fingerprint.bat` (hardcoded `C:\Users\rizki` paths), the `.lnk`, launcher logs, the
PyInstaller spec, the DB backup and two LinkedIn scratch scripts. `Rust Rebuild/`, `desktop/`,
`archive/`, `branding/*.png`, `build/`, `dist/` and `.hermes/` are excluded too.

Root now contains only: `README.md`, `LICENSE` (MIT), `pyproject.toml`, `requirements.txt`,
`.gitignore`, `.env.example`, the launchers, and the package/tests/docs directories.

### Setup and launch (one-time, then one double-click)

| File | What it does |
|---|---|
| `install.bat` / `install.sh` | creates `.venv` (prefers `py -3.12`, falls back to `python`), upgrades pip, installs `requirements.txt` |
| `run.bat` / `run.sh` | dashboard with a console (Ctrl+C stops it); uses `.venv` when present |
| `start-background.bat` / `.sh` | **no console**: launches `nomen_serve.pyw` through `pythonw.exe`, opens the browser |
| `stop-background.bat` / `.sh` | finds the listener on 8123-8140 and kills it, clears `data/nomen.pid` |
| `install-autostart.bat` | adds a hidden Startup shortcut so it runs at login |

`nomen_serve.pyw` reuses an existing instance, takes the first free port from 8123, and writes
`data/nomen.pid`.

### Bugs fixed while making the background mode work

1. **pythonw has no stdout/stderr**, so uvicorn's default logging config raised
   `ValueError` from `logging.config` and the server never started. `nomen_serve.pyw` now points
   stdout/stderr at `data/nomen.log` and passes `log_config=None, access_log=False`.
2. **`/api/health` did not exist** in the Python app (only in the Rust build), so readiness
   checks could never succeed. Added the route.
3. **`stop-background.bat` had a `findstr` regex that cmd rejected** (`. was unexpected`).
   Replaced with a PowerShell `Get-NetTCPConnection` query.
4. **`install.bat` used whatever `python` was first on PATH** (a 3.14 venv here); it now prefers
   `py -3.12` for wheel coverage.
5. **Launcher paths were hardcoded** to `F:\Claude Projects\...` and a specific Python 3.11
   install; `fingerprint/launcher.py` now resolves the repo root relative to the file and uses
   the running interpreter (or the repo `.venv`).

### Verified

- `install.bat` created `.venv`, installed all deps, and `.venv/Scripts/python -c "import fastapi, uvicorn, httpx, dns, phonenumbers, sse_starlette"` passed.
- `start-background.bat` → `pythonw` process, no console, `GET /` 200, `GET /api/health` `{"status":"ok"}`, `data/nomen.pid` written.
- `stop-background.bat` → listener gone, `/` returns 000, pid file removed.
- `tests/test_core.py` 26 checks and `tests/test_workflow_lane.py` 16 checks pass inside the new venv.
- README rewritten for the public repo: lanes table, install paths, background mode, project
  structure, honest limits, license.


## Executable launcher (2026-12-02)

The `.bat` set is fine for people building from source, but for a download-and-run experience the
release ships a PyInstaller build of `nomen_serve.pyw`:

- `py -3.12 -m PyInstaller --onedir --noconsole --name Nomen`
  `--add-data "fingerprint/web/templates;fingerprint/web/templates"`
  `--add-data "fingerprint/web/static;fingerprint/web/static"`
  `--collect-submodules uvicorn --collect-submodules sse_starlette --collect-submodules fingerprint`
  `nomen_serve.pyw`
- same command with `--onefile --name Nomen-standalone` for a single-file variant.

Behaviour of the exe is identical to the source launcher: single instance, first free port from
8123, browser opens when the server answers `/api/health`, `data/` and the log land next to the
executable, and `Nomen.exe --stop` kills the listener and clears the pid file. `--port N` forces a
specific port.

### Fixed: 28 s startup

`_is_nomen()` probed 18 ports with `urlopen(timeout=1.5)`. On Windows a *closed* localhost port
can take ~1.5 s to refuse, so the "already running?" scan alone cost ~27 s before the server even
started. The probe now does a 150 ms TCP `connect_ex` first and only speaks HTTP to an open port.
Measured from source: 28 s -> 4 s.


## Executable icon (2026-12-02)

Both builds embed the NOMEN mark (`fingerprint/web/static/favicon.ico`), generated from
`favicon.svg` at 512 px through headless Chromium, then packed to an ICO with sizes
16/24/32/48/64/128/256 via Pillow. Build flag: `--icon "fingerprint/web/static/favicon.ico"`.
The same ICO is the browser-tab icon, so app and tab match.

Verified by extracting the icon back out of both executables with
`[System.Drawing.Icon]::ExtractAssociatedIcon` and confirming the mark, then re-running each exe:
folder build ready in 5 s, standalone in 7 s, `/api/health` ok, `--stop` closed the port.

Note: `--icon` resources add ~2 MB to the folder exe and ~17 MB to the onefile exe (85 MB total
for the standalone). If the onefile rebuild ends without producing an EXE, delete the old
`dist/Nomen-standalone.exe` first — PyInstaller silently skips the copy when the target is locked.


## Shipped location

Release artifacts are moved out of `dist/` (build output, git-ignored) into **`Packaged App/`**:

```
Packaged App/
  Nomen-windows-x64.zip    85 MB  folder build, ~5 s start   (recommended)
  Nomen-standalone.exe     85 MB  single file, ~7 s start
  README.txt                     how to run, where data goes, SmartScreen note
```

Both files are under GitHub's 100 MB per-file limit, so they can be committed. They still add
~170 MB to the repository; uploading them to a Release instead keeps clone size sane. If you
prefer Releases-only, add `Packaged App/` to `.gitignore`.

Verified after the move: the standalone run from `Packaged App/` answered 200 in 7 s, wrote
`data/` beside itself, and `--stop` closed the port; the zip has 336 entries, passes `testzip`,
and contains `Nomen.exe`, the templates and the static assets.
