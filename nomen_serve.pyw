"""NOMEN background server — no console window, opens the browser.

Designed to be launched by ``pythonw.exe`` (see ``start-background.bat``) so the
dashboard runs as a background task with nothing but the browser tab visible.

- Reuses an already-running NOMEN instance instead of starting a second one.
- Picks the first free port from 8123.
- Writes ``data/nomen.pid`` so ``stop-background.bat`` can find it.
"""

from __future__ import annotations

import json
import os
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

_FROZEN = getattr(sys, "frozen", False)
if _FROZEN:
    os.chdir(os.path.dirname(sys.executable))

# Data and logs live beside the executable in a frozen build, beside the repo
# when run from source.
ROOT = Path(sys.executable).resolve().parent if _FROZEN else Path(__file__).resolve().parent

# Under pythonw.exe there is no console: sys.stdout/sys.stderr are None and
# uvicorn's default logging configuration raises. Send both to a log file.
try:
    (ROOT / "data").mkdir(exist_ok=True)
    _log = open(ROOT / "data" / "nomen.log", "a", encoding="utf-8", buffering=1)
    if sys.stdout is None:
        sys.stdout = _log
    if sys.stderr is None:
        sys.stderr = _log
except Exception:
    pass
PORT_RANGE = range(8123, 8141)


def _open(port: int, timeout: float = 0.15) -> bool:
    """Cheap TCP probe. A closed port on Windows can take ~1.5 s to refuse, and
    scanning 18 of them per start made the launcher look hung for ~28 s."""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout):
            return True
    except OSError:
        return False


def _is_nomen(port: int) -> bool:
    if not _open(port):
        return False
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=1.5) as r:
            return json.loads(r.read(64)).get("status") == "ok"
    except urllib.error.HTTPError:
        # an older build without /api/health still counts as a live instance
        return True
    except Exception:
        return False


def _free(port: int) -> bool:
    with socket.socket() as s:
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def _stop() -> int:
    """--stop: kill whatever is listening on 8123-8140 and clear the pid file."""
    if os.name == "nt":
        cmd = (
            "$ports = 8123..8140; "
            "$p = Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | "
            "Where-Object { $ports -contains $_.LocalPort } | "
            "Select-Object -ExpandProperty OwningProcess -Unique; "
            "if ($p) { $p | ForEach-Object { Stop-Process -Id $_ -Force } ; 'stopped' } else { 'none' }"
        )
        try:
            import subprocess

            out = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", cmd],
                capture_output=True,
                text=True,
                timeout=20,
            ).stdout.strip()
        except Exception:
            out = "failed"
    else:
        import signal
        import subprocess

        out = "none"
        try:
            listed = subprocess.run(
                ["sh", "-c", "ss -ltnp 2>/dev/null | awk '$4 ~ /:(8123|812[4-9]|81[34][0-9])$/ {print $6}'"],
                capture_output=True, text=True, timeout=10,
            ).stdout
            for token in listed.replace("\n", " ").split():
                pid = token.split("pid=")[-1].split(",")[0]
                if pid.isdigit():
                    os.kill(int(pid), signal.SIGTERM)
                    out = "stopped"
        except Exception:
            pass

    try:
        (ROOT / "data" / "nomen.pid").unlink(missing_ok=True)
    except Exception:
        pass
    print(f"NOMEN stop: {out}")
    return 0


def main() -> int:
    if "--stop" in sys.argv:
        return _stop()
    if "--help" in sys.argv or "-h" in sys.argv:
        print("NOMEN — identity dashboard\n")
        print("  Nomen.exe            start the dashboard and open the browser")
        print("  Nomen.exe --stop     stop a running instance")
        print("  --port N             bind a specific port (default: first free from 8123)")
        return 0
    # A second copy should not fight for a port: open the existing instance.
    for port in PORT_RANGE:
        if _is_nomen(port):
            webbrowser.open(f"http://127.0.0.1:{port}")
            return 0

    requested = None
    if "--port" in sys.argv:
        try:
            requested = int(sys.argv[sys.argv.index("--port") + 1])
        except (IndexError, ValueError):
            requested = None
    port = requested if (requested and _free(requested)) else next(
        (p for p in PORT_RANGE if _free(p)), None
    )
    if port is None:
        return 1

    def serve() -> None:
        # pythonw has no stderr, so a crash here would be invisible: log it.
        _t0 = time.monotonic()
        try:
            print(f"[serve] thread start", flush=True)
            import uvicorn

            print(f"[serve] uvicorn imported {time.monotonic() - _t0:.1f}s", flush=True)
            from fingerprint.web.app import app

            print(f"[serve] app imported {time.monotonic() - _t0:.1f}s", flush=True)

            # log_config=None: do not reconfigure logging (no console to write to)
            config = uvicorn.Config(
                app,
                host="127.0.0.1",
                port=port,
                log_level="warning",
                log_config=None,
                access_log=False,
            )
            print(f"[serve] config ready {time.monotonic() - _t0:.1f}s", flush=True)
            uvicorn.Server(config).run()
        except Exception:
            import traceback

            try:
                (ROOT / "data").mkdir(exist_ok=True)
                (ROOT / "data" / "serve-error.log").write_text(traceback.format_exc(), encoding="utf-8")
            except Exception:
                pass

    threading.Thread(target=serve, daemon=True).start()
    # One-file builds unpack for ~20 s on first start; wait up to 45 s before
    # opening the browser so the user never lands on a connection-refused page.
    for _ in range(450):
        if _is_nomen(port):
            break
        time.sleep(0.1)

    try:
        (ROOT / "data").mkdir(exist_ok=True)
        (ROOT / "data" / "nomen.pid").write_text(str(os.getpid()), encoding="utf-8")
    except Exception:
        pass

    webbrowser.open(f"http://127.0.0.1:{port}")
    while True:
        time.sleep(3600)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(0)
