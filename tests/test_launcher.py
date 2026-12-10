"""Launcher port logic: a foreign server must never pass as NOMEN.

The bug this guards against: ``_is_nomen`` used to return True on any HTTP
error, so a SpiderFoot (or any) server sitting on 8123 was treated as a live
NOMEN instance — the launcher opened the wrong page and ``--stop`` killed the
foreign process.
"""

from __future__ import annotations

import importlib.util
import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

_spec = importlib.util.spec_from_file_location("nomen_serve", REPO / "nomen_serve.pyw")
assert _spec is not None and _spec.loader is not None, "cannot load nomen_serve.pyw"
nomen_serve = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(nomen_serve)


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class _Server:
    """Tiny HTTP server whose replies are decided by ``handler_body``."""

    def __init__(self, body: bytes, status: int = 200, health_status: int | None = None):
        self.body = body
        self.status = status
        self.health_status = health_status
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                if self.path.startswith("/api/health"):
                    code = outer.health_status if outer.health_status is not None else outer.status
                else:
                    code = outer.status
                self.send_response(code)
                self.send_header("Content-Type", "application/json" if code < 400 else "text/plain")
                self.send_header("Content-Length", str(len(outer.body)))
                self.end_headers()
                self.wfile.write(outer.body)

            def log_message(self, format, *args):  # noqa: A002 - silence
                pass

        self.port = _free_port()
        self.httpd = HTTPServer(("127.0.0.1", self.port), Handler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)


# --- fingerprint -----------------------------------------------------------

# A 404 JSON server, exactly what SpiderFoot's routes look like from outside.
with _Server(b'{"error":"not found"}', status=404) as s:
    assert nomen_serve._is_nomen(s.port) is False, "404 server must not pass as NOMEN"
print("ok foreign 404 rejected")

# A server that answers anything with 200 but is not NOMEN.
with _Server(b"<html><title>SpiderFoot</title></html>") as s:
    assert nomen_serve._is_nomen(s.port) is False, "200 non-NOMEN page must not pass"
print("ok foreign 200 page rejected")

# status ok but no app tag, and no NOMEN title: still not us.
with _Server(b'{"status":"ok"}') as s:
    assert nomen_serve._is_nomen(s.port) is False, "bare status:ok must not pass"
print("ok bare status ok rejected")

# The real signature.
with _Server(json.dumps({"status": "ok", "app": "nomen", "version": "0.2.0"}).encode()) as s:
    assert nomen_serve._is_nomen(s.port) is True, "health with app=nomen must pass"
print("ok nomen health accepted")

# Legacy build: status ok, no app tag, but the dashboard title is served.
with _Server(b'<html><head><title>NOMEN \xe2\x80\x94 Identity Intelligence</title></head></html>') as s:
    assert nomen_serve._is_nomen(s.port) is True, "legacy dashboard title must pass"
print("ok legacy title accepted")

# --- port availability -----------------------------------------------------

with _Server(b'{"status":"ok","app":"nomen"}') as s:
    assert nomen_serve._free(s.port) is False, "occupied port must not report free"

closed = _free_port()
assert nomen_serve._free(closed) is True, "unused port must report free"
print("ok free/occupied detection")

# --- port file -------------------------------------------------------------

nomen_serve._write_port_file(4321)
assert nomen_serve._read_port_file() == 4321, "port file must round-trip"
nomen_serve.PORT_FILE.unlink(missing_ok=True)
assert nomen_serve._read_port_file() is None, "missing port file must read as None"
print("ok port file round-trip")

# The scan range must be wide enough that one busy port cannot break it.
assert len(list(nomen_serve.PORT_RANGE)) >= 20, "port range too narrow"
print("ok port range width", len(list(nomen_serve.PORT_RANGE)))
