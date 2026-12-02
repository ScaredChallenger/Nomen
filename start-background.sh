#!/usr/bin/env bash
# Start NOMEN detached (no terminal), open the browser.
cd "$(dirname "$0")"
PY=.venv/bin/python
[ -x "$PY" ] || PY=python3
nohup "$PY" nomen_serve.pyw >/dev/null 2>&1 &
sleep 2
echo "NOMEN is starting in the background. Open http://127.0.0.1:8123 if the browser did not."
