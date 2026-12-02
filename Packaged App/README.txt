NOMEN — packaged app
====================

Two ways to run, both need no Python and show no console window.

1) Recommended: Nomen-windows-x64.zip
   - Right-click, "Extract All", pick any folder.
   - Double-click Nomen.exe inside.
   - Your browser opens on http://127.0.0.1:8123
   - Stop it with: Nomen.exe --stop   (or Task Manager)

2) Single file: Nomen-standalone.exe
   - Copy it anywhere and double-click.
   - Same behaviour; it unpacks itself on first run, so starts a few seconds slower.

Where your data goes
--------------------
A folder named "data" is created next to the executable:
  data/fingerprint_history.db   search history
  data/opsec.db                 egress/burn ledger
  data/egress.json             proxy pool
  data/nomen.pid                pid of the running instance
  data/nomen.log                server log
Delete that folder to reset everything.

Useful options
--------------
  Nomen.exe --stop          stop the running instance
  Nomen.exe --port 9000     force a specific port (default: first free from 8123)

Notes
-----
- Windows SmartScreen may warn on first launch because the executable is not
  code-signed. "More info" -> "Run anyway", or run the folder build from the zip.
- Tier 2 platforms (Instagram/TikTok/LinkedIn/Facebook) need a headless browser,
  which is not bundled. The dashboard works fully without it.
- Everything runs locally. No telemetry, no accounts, no API keys required.

License: MIT (see LICENSE in the repository root).
