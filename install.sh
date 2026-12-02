#!/usr/bin/env bash
# One-time setup: create a local virtualenv and install the dependencies.
set -e
cd "$(dirname "$0")"

PY=${PYTHON:-python3}
if ! command -v "$PY" >/dev/null 2>&1; then
    echo "python3 was not found. Install Python 3.11 or newer." >&2
    exit 1
fi

if [ ! -x ".venv/bin/python" ]; then
    echo "[1/3] Creating .venv ..."
    "$PY" -m venv .venv
else
    echo "[1/3] .venv already exists."
fi

echo "[2/3] Updating pip ..."
.venv/bin/python -m pip install --quiet --upgrade pip

echo "[3/3] Installing NOMEN dependencies ..."
.venv/bin/python -m pip install -r requirements.txt

cat <<'EOF'

Done. Start it with:
  ./run.sh                  # console visible
  ./start-background.sh     # detached, opens the browser

Optional, for Tier 2 JS platforms:
  .venv/bin/python -m pip install playwright
  .venv/bin/python -m playwright install chromium
EOF
