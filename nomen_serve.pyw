"""NOMEN background server — no console window, opens the browser.

Designed to be launched by ``pythonw.exe`` (see ``start-background.bat``) so the
dashboard runs as a background task with nothing but the browser tab visible.

- Reuses an already-running NOMEN instance instead of starting a second one.
- Picks the first free port from ``NOMEN_PORT`` (default 8123), scanning 77
  ports, and never mistakes a foreign listener (SpiderFoot, a dev server) for
  its own instance: a port counts as NOMEN only if ``/api/health`` reports
  ``app="nomen"`` or the root page is the NOMEN dashboard.
- Writes ``data/nomen.port`` (port + pid) so ``--stop`` targets exactly the
  process this launcher started and leaves unrelated services alone.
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
_PORT_START = int(os.environ.get("NOMEN_PORT") or 8123)
PORT_RANGE = range(_PORT_START, _PORT_START + 77)
PORT_FILE = ROOT / "data" / "nomen.port"
PID_FILE = ROOT / "data" / "nomen.pid"


def _open(port: int, timeout: float = 0.15) -> bool:
    """Cheap TCP probe. A closed port on Windows can take ~1.5 s to refuse, and
    scanning 18 of them per start made the launcher look hung for ~28 s."""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout):
            return True
    except OSError:
        return False


def _is_nomen(port: int) -> bool:
    """True only if the listener on ``port`` is NOMEN itself.

    The earlier version returned True on any HTTP error, so any other server on
    a NOMEN port (SpiderFoot, a dev server) looked like a running instance: the
    launcher opened the wrong page and ``--stop`` killed a foreign process.
    """
    if not _open(port):
        return False
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=1.5) as r:
            data = json.loads(r.read(512) or b"{}")
        if data.get("app") == "nomen":
            return True
        if data.get("status") != "ok":
            return False
        # status ok without the app tag: older NOMEN build. Fall through to the
        # page-title check.
    except Exception:
        pass
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=1.5) as r:
            head = r.read(4096).decode("utf-8", "ignore")
        return "NOMEN" in head.upper() and "identity" in head.lower()
    except Exception:
        return False


def _free(port: int) -> bool:
    with socket.socket() as s:
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def _write_port_file(port: int) -> None:
    try:
        PORT_FILE.parent.mkdir(exist_ok=True)
        PORT_FILE.write_text(f"{port}\n{os.getpid()}\n", encoding="utf-8")
        PID_FILE.write_text(str(os.getpid()), encoding="utf-8")
    except Exception:
        pass


def _read_port_file() -> int | None:
    try:
        return int(PORT_FILE.read_text(encoding="utf-8").split("\n")[0].strip())
    except Exception:
        return None


def _owner_pid(port: int) -> int | None:
    """PID listening on ``port``, or None."""
    try:
        import subprocess

        if os.name == "nt":
            cmd = (
                f"$c = Get-NetTCPConnection -State Listen -LocalPort {port} -ErrorAction SilentlyContinue "
                "| Select-Object -First 1 -ExpandProperty OwningProcess; if ($c) { $c }"
            )
            out = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", cmd],
                capture_output=True, text=True, timeout=15,
            ).stdout.strip()
        else:
            raw = subprocess.run(
                ["sh", "-c", f"ss -ltnp 2>/dev/null | awk '$4 ~ /:{port}$/ {{print $6}}'"],
                capture_output=True, text=True, timeout=10,
            ).stdout
            out = raw.split("pid=")[-1].split(",")[0].strip() if "pid=" in raw else ""
        return int(out) if out.isdigit() else None
    except Exception:
        return None


def _kill(pid: int) -> bool:
    try:
        import subprocess

        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(pid), "/F", "/T"], capture_output=True, timeout=15)
        else:
            import signal

            os.kill(pid, signal.SIGTERM)
        return True
    except Exception:
        return False


def _stop() -> int:
    """--stop: stop the NOMEN instance, never a foreign listener.

    Lookup order: the port recorded in ``data/nomen.port``, then every port in
    range that passes the NOMEN fingerprint. Anything that is not NOMEN is left
    running, whatever service it is.
    """
    candidates: list[int] = []
    recorded = _read_port_file()
    if recorded:
        candidates.append(recorded)
    candidates += [p for p in PORT_RANGE if p not in candidates]

    stopped: list[str] = []
    for port in candidates:
        if not _is_nomen(port):
            continue
        pid = _owner_pid(port)
        if pid and pid != os.getpid() and _kill(pid):
            stopped.append(f"port {port} (pid {pid})")
            break

    for f in (PORT_FILE, PID_FILE):
        try:
            f.unlink(missing_ok=True)
        except Exception:
            pass

    print("NOMEN stop: stopped " + ", ".join(stopped) if stopped else "NOMEN stop: nothing running")
    return 0


def main() -> int:
    if "--stop" in sys.argv:
        return _stop()
    if "--help" in sys.argv or "-h" in sys.argv:
        print("NOMEN — identity dashboard\n")
        print("  Nomen.exe            start the dashboard and open the browser")
        print("  Nomen.exe --stop     stop the NOMEN instance")
        print(f"  --port N             bind a specific port (default: first free from {_PORT_START})")
        print("  NOMEN_PORT=N         change the starting port (environment variable)")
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
        print(f"NOMEN: no free port in {PORT_RANGE.start}-{PORT_RANGE.stop - 1}")
        return 1
    if requested and port != requested:
        print(f"NOMEN: port {requested} is taken, using {port}", flush=True)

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

    _write_port_file(port)
    threading.Thread(target=serve, daemon=True).start()
    # One-file builds unpack for ~20 s on first start; wait up to 45 s before
    # opening the browser so the user never lands on a connection-refused page.
    for _ in range(450):
        if _is_nomen(port):
            break
        time.sleep(0.1)

    webbrowser.open(f"http://127.0.0.1:{port}")
    while True:
        time.sleep(3600)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(0)
