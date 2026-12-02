#!/usr/bin/env bash
# NOMEN dashboard launcher — Linux/macOS
cd "$(dirname "$0")"

PY=python3
[ -x ".venv/bin/python" ] && PY=.venv/bin/python

if ! command -v "$PY" >/dev/null 2>&1; then
    echo "python3 was not found on PATH. Install Python 3.11+ first."
    exit 1
fi
if ! "$PY" -c "import fastapi" >/dev/null 2>&1; then
    echo "Dependencies are missing. Run ./install.sh first."
    exit 1
fi
echo "Starting NOMEN dashboard on http://127.0.0.1:8123"
exec "$PY" -m fingerprint.web.app --host 127.0.0.1 --port 8123
