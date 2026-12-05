# NOMEN — AGENTS.md

Self-hosted identity intelligence (OSINT) dashboard + CLI. Python package import name is `fingerprint`. Serves a FastAPI dashboard on `127.0.0.1:8123` by default.

## Dev environment

Setup from repo root:
```
python -m venv .venv
.venv/bin/pip install -r requirements.txt
```
Equivalent one-shot: `./install.sh` (Linux/macOS) or `install.bat` (Windows).

Start the dashboard:
```
.venv/bin/python -m fingerprint.web.app --host 127.0.0.1 --port 8123
```
Or `./run.sh` / `run.bat` (uses `.venv/bin/python` if present).

Optional extras (not required): `pip install playwright && playwright install chromium` (Tier 2 JS-rendered platforms), `pip install python-whois` (richer domain WHOIS). Code degrades gracefully without them.

## Build & test

No pytest. Tests are standalone assert scripts in `tests/` using a `check(label, cond, detail)` helper. Run any suite directly:

```
.venv/bin/python tests/test_core.py
.venv/bin/python tests/test_ssrf_private_target.py
.venv/bin/python tests/test_batch.py
```

Verify a file compiles:
```
.venv/bin/python -m py_compile <file>
```

Exit code 0 = all checks passed; 1 = failures. Full suite: 13 files, 440 checks.

## Conventions

- Every module starts with `from __future__ import annotations`.
- Shared constants live in `fingerprint/constants.py`: `USER_AGENT`, `DEFAULT_TIMEOUT` (15.0), `DEFAULT_HTTP_TIMEOUT` (10.0). Do not redeclare these locally.
- `client.py` keeps its own `USER_AGENT = "Fingerprint/0.1.0 ..."` (different string, purpose-specific — leave it untouched).
- SSRF guard: `is_private_target(host)` from `fingerprint.client` — apply before any outbound network sink.
- Errors: sanitized responses, `logging.getLogger("nomen")` server-side, HTTP 400 for `ValueError`, 500 otherwise (see `_err()` in `fingerprint/web/app.py`).
- Runtime data goes in `data/` (databases, settings, watchlist, batch jobs, OPSEC ledger). Never commit `data/` or `.env` (both gitignored).
- Tests insert repo root into `sys.path` and import `fingerprint.*` directly.
- Commit style: conventional commits, lowercased, ≤50-char title.

## Pitfalls

- Port `8123` may already be in use; the background launcher picks the first free port from 8123.
- Some test files call `sys.exit()` at module level — they run standalone, not under pytest.
- Server binds `127.0.0.1` only (localhost, single-operator). Do not expose behind a reverse proxy without adding auth.
- `.env` holds optional tokens (`GITHUB_TOKEN`, `GMAIL_OAUTH_TOKEN`, `GRAMMARLY_API_KEY`, `LINKEDIN_*`). Copy `.env.example` to `.env`; never commit `.env`.
- `data/` is created at runtime and gitignored — do not hand-edit generated databases.

## Trust boundary

The server binds `127.0.0.1` only (localhost, single-operator). There is no
login, session, or access control. Any user or process on the same machine can
reach `127.0.0.1:8123`, and a site the operator visits can send requests to
`localhost:8123` from the browser. Do not expose the port behind a reverse
proxy without adding authentication in front.
