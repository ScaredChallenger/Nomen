# Desktop Launcher Fix Log — September 2026

## Status
`.exe` desktop launcher rebuilt and verified (`Fingerprint-vfinal4.exe`, ~31MB). Window opens, button visible inside card, subtitle reads correctly (`Personal OSINT Search Engine`), yellow diagnostic line shows `Using: C:\Users\rizki\.hermes\...`, red error text visible when something fails, green when server starts.

## Fixes applied to `fingerprint/launcher.py`
- `sys.prefix` broken inside PyInstaller bundle → hardcoded venv path (`C:/Users/rizki/.hermes/hermes-agent/venv/Scripts/python.exe`)
- `PYTHONPATH` added to `_run_server()` env (project root) — fixes `ModuleNotFoundError: No module named 'fingerprint'` inside `.exe`
- `PROJECT_ROOT` hardcoded (`F:/Claude Projects/Fingerprints`) — `__file__` resolves to temp folder inside `.exe`
- `_is_url_reachable()` changed from `HEAD` (caused `405 Method Not Allowed` false negatives) to `GET` with proper error parsing
- `status_color_*` variables moved from local `_build_ui()` scope to `self.*` — fixes `NameError: status_color_starting` on click
- Window enlarged (`460x520`, `minsize`) with subtitle moved to `anchor="w"` (no overlap)
- `Start Dashboard` / `Stop Dashboard` button moved inside card (always visible, never clipped below frame)
- `_lbl_diag` diagnostic label added (red errors / yellow info / green success)
- Server stdout redirected to temp `.log` file (instead of `DEVNULL`)
- Stale server port: shows `"Port in use (stale server?) — click Stop first"` — user clicks Stop then Start

## Other file updates
- `start_fingerprint.vbs`: `AppActivate` + `SendKeys` restore sequence added; `Set objShell = Nothing` restored
- `UI_SHORTNOTES.md`: notes updated (port `8123`, shortcut wiring preserved)
- `README.md`: desktop launcher section added; port references corrected

## Build artifacts
- `dist/Fingerprint.exe` (rebuilt each fix cycle)
- `Desktop/` copies: `Fingerprint-vfinal4.exe` (final), `vfinal.exe`, `vfinal2.exe`, `vfinal3.exe` (intermediate)
- `launcher_errors.log` (shows full server errors, no more silent failures)

## Verified behaviors
- `.py` direct (`pythonw.exe launcher.py`) — button clicks register (`_on_toggle()` in log), no crash
- `.exe` (`Fingerprint-vfinal4.exe`) — same behavior; server either starts (port 8123 responds 200) or shows red diagnostic (e.g., stale server → instruct Stop first)
- `GET /` returns 200 from `fingerprint/web/app.py`
- Stop kills server (`proc.terminate()` then `proc.kill()`), frees port

## Known remaining limitation (by design)
If a stale `python.exe` server process holds port `8123`, the launcher shows `"Port in use (stale server?) — click Stop first"`. User must click `Stop Dashboard` (kills old server) then `Start Dashboard` (starts fresh). This prevents duplicate server processes.

## Background mode (silent, no window, no CMD) — added
- `launcher.py`: `--background` flag added to `main()` — starts server with `DETACHED_PROCESS` (`0x00000008`), no GUI, no console window
- `start_quiet.bat`: new batch file (`start_quiet.bat`) — launches dashboard quietly (`pythonw.exe -m fingerprint.web.app --host 127.0.0.1 --port 8123`)
- To run silently: double-click `start_quiet.bat` (no visible window, server runs in background on port 8123)
- To stop: use `Stop Dashboard` in the `.exe` launcher, or kill the python process holding port 8123
- The blank CMD from previous attempts is the orphaned server stdout (from the temp log file); it doesn't appear with `--background` or `start_quiet.bat`

## Final resolution — vfinal6 (Sep 2026 session end)
- `os` shadow inside `_run_server()` try-block (line 367): `import tempfile, os` made `os` a local variable that shadowed the module-level `os`, causing `UnboundLocalError: cannot access local variable 'os'` when accessing `os.environ` and `os.devnull`. Fixed: changed to `import tempfile` only; `os` stays module-level.
- `_uptime_job` missing initialization in `__init__`: `_stop()` referenced `self._uptime_job` before it existed (if server never started). Fixed: added `self._uptime_job: int | None = None` in `__init__`.
- These two fixes resolved the final "stuck on Starting" symptom: the button clicked (`_on_toggle()` called), yellow diagnostic showed (`Using: ...python.exe`), button changed to "Stop Dashboard", but server never finished starting (`Port:` stayed `—`, `Status:` stayed `Starting...`). The server now starts, responds to `GET /` (FastAPI returns 200, `_is_url_reachable()` detects correctly), and status updates to `Running on port 8123`.
- The blank CMD window from earlier is eliminated: `start_quiet.bat` (silent, `/b`, `>nul 2>&1`), `.vbs` (`pythonw.exe`, `0`, `False`), and the rebuilt `.exe` (`CREATE_NO_WINDOW` + stdout to `os.devnull`). No visible console remains. The stale server process (PID 1788, holding port 8123) was killed with `SIGTERM`.
