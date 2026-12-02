"""NOMEN desktop entry — double-click to open the dashboard as an application.

Uses pywebview (Edge WebView2 on Windows 10/11) when installed so the dashboard
runs inside a real window; closing the window stops the server. Without
pywebview it falls back to the default browser with a background server.

Run it with plain ``python`` for a console, or associate ``.pyw`` with
``pythonw.exe`` for a fully windowless launch.
"""

from __future__ import annotations

import os
import socket
import sys
import threading
import time
import urllib.request

# In a frozen (PyInstaller) build, land live data next to the executable
# instead of wherever the shell happened to be.
if getattr(sys, "frozen", False):
    os.chdir(os.path.dirname(sys.executable))


def _find_port() -> int:
    for port in range(8123, 8141):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    return 8123


PORT = _find_port()
URL = f"http://127.0.0.1:{PORT}"


def _serve() -> None:
    import uvicorn

    from fingerprint.web.app import app

    config = uvicorn.Config(app, host="127.0.0.1", port=PORT, log_level="warning")
    uvicorn.Server(config).run()


def _wait_ready() -> bool:
    for _ in range(100):
        try:
            urllib.request.urlopen(URL + "/", timeout=1)
            return True
        except Exception:
            time.sleep(0.1)
    return False


def _main() -> None:
    t = threading.Thread(target=_serve, daemon=True)
    t.start()
    if not _wait_ready():
        print("dashboard failed to start")
        return

    try:
        import webview
    except ImportError:
        import webbrowser

        webbrowser.open(URL)
        print(f"NOMEN running at {URL} — press Ctrl+C to stop")
        try:
            t.join()
        except KeyboardInterrupt:
            pass
        return

    webview.create_window(
        "NOMEN — Identity Intelligence",
        URL,
        width=1320,
        height=880,
        min_size=(1000, 640),
    )
    webview.start()


if __name__ == "__main__":
    _main()
