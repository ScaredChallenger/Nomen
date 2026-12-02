# NOMEN — Identity Intelligence

Self-hosted, open-source identity lookup that runs on your own machine. One query fans out
across public platforms and public records: usernames, emails, phone numbers, names, domains
and IP addresses. No cloud, no accounts, no tracking, no API keys required.

![NOMEN dashboard](docs/screenshots/dashboard-dark.png)

## Why this exists

Most "identity search" sites are SaaS: you upload your target to someone else's server, pay per
lookup, and get a black box. NOMEN does the opposite — the dashboard, the checkers and the data
stay local, every finding keeps its source, and the whole engine is readable Python you can
extend.

## What it does

| Lane | What you get |
|---|---|
| **Username** | Sweep across public platforms in parallel; hits, profile URLs, extracted fields |
| **Email** | Per-platform probe engine with verified registered-vs-free differentials, plus an aggregate card |
| **Phone** | Parsing, carrier/region hints and a public WhatsApp profile probe |
| **People** | Derived handle shapes (firstlast, first.last, flast, …) probed on public APIs |
| **Domain / Data** | DNS (A/AAAA/MX/NS/TXT), TLS certificate, HTTP fingerprint, WHOIS netblock |
| **IP** | Geolocation, ASN/org, PTR, WHOIS, and a map link |
| **Origin hunt** | CT subdomains + favicon + certificate + netblock clustering, scored candidates with reasons |
| **Graph** | Every hit becomes provenance-tagged nodes and edges you can pivot through |
| **Watchlist** | Save a target, re-run later, see only what changed |
| **Batch** | Paste a list, paced queue, per-item results, CSV export |
| **OPSEC** | Egress proxy pool, burn tracking, and a skip for sources already burned |

Plus a resolver CLI, an evidence bundle (zip with `report.json`, `report.md`, checksums) and an
MCP server for agent use.

## Install

### Windows — no Python needed

Prebuilt binaries live in **`Packaged App/`** in this repo (and on the Releases page):
`Nomen-windows-x64.zip` (recommended) and `Nomen-standalone.exe`.

1. Download **`Nomen-windows-x64.zip`** and unzip it anywhere.
2. Double-click **`Nomen.exe`**. It starts the server, then opens
   <http://127.0.0.1:8123> in your browser. There is no console window.
3. Stop it with **`Nomen.exe --stop`** (or Task Manager).

Your database, settings and logs are written to `data/` beside the executable. The zip is
self-contained: Python, the dashboard assets and every dependency are inside.

> Measured start-to-browser: the folder build in the zip takes ~5 s, the single-file
> `Nomen-standalone.exe` ~6 s. Both are self-contained — no Python, no console, no `.bat`.

### From source (any OS)

Requires **Python 3.11+**.

```bash
git clone https://github.com/ScaredChallenger/Nomen.git && cd Nomen
./install.sh              # or install.bat on Windows: creates .venv + deps
./run.sh                  # console visible
./start-background.sh     # detached, opens the browser
./stop-background.sh
```

Windows helpers: `install.bat`, `run.bat`, `start-background.bat`, `stop-background.bat`,
and `install-autostart.bat` to launch at login.

### Linux / macOS

```bash
./install.sh
./run.sh                  # console visible
./start-background.sh     # detached, opens the browser
./stop-background.sh
```

### Or with pip

```bash
pip install -e .
nomen-web                 # dashboard
nomen search octocat      # resolver CLI
nomen-mcp                 # stdio MCP server, for agents
```

### Optional extras

```bash
# Tier 2 platforms (Instagram/TikTok/LinkedIn/Facebook) need a headless browser
pip install playwright && playwright install chromium

# richer domain WHOIS
pip install python-whois

# desktop window instead of a browser tab (pywebview)
pip install -e ".[app]" && python nomen_app.pyw
```

## Running it invisibly

`start-background.bat` launches `nomen_serve.pyw` through `pythonw.exe`, so there is **no console
window**. The script:

- reuses an already-running instance instead of starting a second one,
- takes the first free port from 8123,
- opens your default browser,
- writes `data/nomen.pid` so `stop-background.bat` can find it.

For a real Windows background task (start at login, survive logoff) use the Startup shortcut
from `install-autostart.bat`, or register `start-background.bat` in Task Scheduler with
"Run whether user is logged on or not".

## Configuration

Everything optional; the app runs fully keyless.

- **`.env`** — optional API tokens (`GITHUB_TOKEN` raises the GitHub rate limit). Copy
  `.env.example` to `.env`.
- **`data/settings.json`** — history on/off, graph on/off, timeout, concurrency, optional
  HIBP/Dehashed keys.
- **`data/`** — created at runtime: history, watchlist, batch jobs, OPSEC ledger, proxy pool.
  Nothing there is committed.

## Screenshots

| | |
|---|---|
| ![Light theme](docs/screenshots/dashboard-light.png) | ![Batch](docs/screenshots/batch.png) |
| ![Watchlist](docs/screenshots/watchlist.png) | ![Origin hunt](docs/screenshots/origin-hunt.png) |

## Project structure

```
.
├─ fingerprint/            the package (import name kept for stability)
│  ├─ checkers/            one checker per lane (username, email, phone, ip, people, domain)
│  ├─ sources/             crt.sh, favicon, TLS cluster, netblock, PGP, mail DNS, org chart
│  ├─ web/                 FastAPI app, templates, static assets (dashboard)
│  ├─ origin.py            origin hunt composite
│  ├─ batch.py             batch queue
│  ├─ watchlist.py         snapshots + diffing
│  ├─ alerts.py            ntfy / webhook notifications
│  ├─ scheduler.py         in-app watch loop
│  ├─ evidence.py          per-field provenance
│  ├─ opsec.py             proxy pool + burn ledger
│  ├─ registry.py          platform registry
│  └─ cli.py / nomen_cli.py
├─ tests/                  assert-based suites, no test framework needed
├─ docs/                   design notes, probe status, screenshots
├─ branding/               brand sheet (HTML)
├─ install.bat / .sh       one-time setup
├─ run.bat / .sh           start with a console
├─ start-background.bat/sh start invisible, open the browser
├─ stop-background.bat/sh  stop it
├─ install-autostart.bat   launch at login (Windows)
├─ nomen_serve.pyw         background server entry (pythonw)
├─ nomen_app.pyw           optional native window (pywebview)
└─ pyproject.toml / requirements.txt
```

## Development

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python tests/test_core.py          # each suite is standalone
.venv/bin/python -m fingerprint.web.app --port 8150
```

Suites are plain asserts with a `check(label, condition, detail)` helper — no pytest required.
The full set runs green: 13 files, 440 checks.

## Honest limits

- Public sources only: nothing here logs into an account or bypasses a paywall.
- Login-walled platforms (Instagram, Facebook, TikTok, Pinterest, Telegram) answer 200 for any
  handle, so NOMEN reports them as *undetermined* with a profile link rather than guessing.
- Some sources rate-limit aggressively (Reddit, Medium, LinkedIn); those show up as errors, not
  as "no account".
- Smoke-tested on Windows 11; Linux/macOS should work but are less exercised.
- The experimental Rust rebuild under `Rust Rebuild/` is **not** part of this release.

## License

MIT — see [LICENSE](LICENSE).
