# NOMEN — features, limits, and how to extend it

Reference for maintainers. Every claim below points at the file that implements it, so you can
verify instead of trusting this document.

- Version: v0.2.0 (`a492af9`)
- Repo: https://github.com/ScaredChallenger/Nomen
- Canonical working copy: `G:\Claude Projects\Nomen` (the `F:\Claude Projects\Fingerprints`
  folder holds only `Packaged App\`)

---

## 1. Shape of the thing

A local-first OSINT dashboard. FastAPI serves a single-page vanilla-JS UI; checkers do the
lookups; nothing leaves the machine except the probes themselves.

| Path | What lives there |
|---|---|
| `fingerprint/checkers/` | one module per platform or per query type |
| `fingerprint/registry.py` | `PLATFORMS` — 55 platform definitions (URL, API, tier, fields) |
| `fingerprint/searcher.py` | query → checker dispatch, alias mapping (`username`, `email`, `phone`, `name`, `domain`, `address`, `ip`, `people`, `map`, `data`, `ip_lookup`) |
| `fingerprint/web/app.py` | 49 routes: 9 pane APIs, `/stream` SSE, settings, watchlist, batch, alerts, OPSEC, bundle |
| `fingerprint/web/templates/dashboard.html` | all panes in one file |
| `fingerprint/web/static/js/app.js` | UI logic, streaming, favicon resolution |
| `fingerprint/models.py` | `SearchResult`, `ProfileFields` — the result contract |
| `fingerprint/evidence.py`, `provenance.py` | per-field provenance stamps |
| `fingerprint/origin.py` | origin hunt (crt.sh + favicon/cert clustering) |
| `fingerprint/egress_router.py`, `client.py` | proxy selection, burn checks |
| `fingerprint/batch.py` | queued jobs, pacing, budgets, recovery |
| `fingerprint/alerts.py`, `watcher.py`, `scheduler.py` | diffing, channels, interval loop |
| `fingerprint/opsec.py` | egress ledger (SQLite) |
| `fingerprint/graph.py` | relationship edges for the graph pane |
| `fingerprint/cli.py`, `nomen_cli.py` | CLI entry points |
| `fingerprint/mcp_server.py` | MCP server (stdio transport) |
| `nomen_serve.pyw` | packaged launcher: single instance, port picking, `--stop` |
| `tests/test_*.py` | 13 assert-based files, ~430 assertions, no framework |

---

## 2. Features, lane by lane

### Username lane — 55 platforms, tiered

`fingerprint/registry.py` + one checker per platform in `checkers/` (github, gitlab, reddit,
bluesky, steam, soundcloud, bandcamp, deviantart, dribbble, behance, medium, substack,
wordpress, tumblr, twitch, vimeo, youtube, patreon, pixiv, lastfm, mixcloud, discogs, strava,
itch.io, gamejolt, goodreads, hashnode, carrd, linktree, flipboard, blogger, artstation,
tripadvisor, somethingawful, dev.to …).

Each `Platform` carries `check_method` (`http` / `api` / `playwright`), `api_endpoint`,
`rate_limit`, `auth_required`, and the field list it can return. Tier 1 = plain HTTP or public
JSON, no browser needed.

Verdicts are `taken` / `free` / `unknown` / `unreliable`. Hits carry the fields actually
extracted — never a template filled with guesses.

### Email lane — 8 live probes + differential aggregate

`checkers/email.py` plus `checkers/email_probes/`: `adobe`, `duolingo`, `freelancer`,
`lastpass`, `mailru`, `microsoft`, `spotify`, `twitter`.

Every probe runs the same built-in control so a "exists" verdict is only reported when the
taken response and the control response actually differ. A probe whose two responses look
identical is retired rather than patched — that is why the count is 8 and not 18.

The aggregate card reports `Sources hit: N / M`, names each miss, and lists what was excluded
and why (login-required endpoints, OAuth-only flows, no public email→profile endpoint).

### People lane — derived handles

`checkers/people.py`. Turns a name into plausible handle shapes (firstlast, first.last,
f.last, f-last, plus separators) and runs them through the username lane. It never searches
bare `first` or `last` — that produces noise, not people.

### Domain lane

`checkers/domain.py` (per-platform) + `checkers/domain_data.py` (registry-driven): DNS records,
HTTP status chain, certificate names, WHOIS (parsed with leading-whitespace and `\r\r\n`
tolerance), crt.sh subdomain enumeration, plus name/email/address pivots on registrant data
where public.

### IP lane

`checkers/ip.py`. Accepts a bare IP, hostname, or URL (resolved first). Returns geo, ASN,
organisation, PTR, and CDN classification. Private, loopback, link-local and reserved ranges
are refused by design. CDN detection uses static CIDR ranges (Cloudflare, Fastly, CloudFront)
plus a PTR/hostname table — a hit means "do not chase this as an origin".

### Origin hunt

`fingerprint/origin.py`. crt.sh subdomain enumeration → resolve → favicon hash and certificate
cluster → IP /24 co-tenancy scoring → ranked candidates with the evidence for each score.
Degrades to SAN/common-host fallback when crt.sh is unreachable; the failure lands in `gaps`,
never as a crash.

### Graph

`fingerprint/graph.py` (server) + `app.js` (client). Builds edges between results (shared
domain, shared handle, shared IP, watchlist membership). The dashboard caps derived keys per
result at 10 (`emailKeys/userKeys/nameKeys.slice(0, 10)`) and the server clamps
`neighbours(limit=…)` to 500, so a large result set cannot melt the browser layout.

### Watchlist + alerts + scheduler

`watchlist.py` stores targets; `watcher.py` diffs a stored snapshot against a fresh run;
`alerts.py` delivers to ntfy or a webhook; `scheduler.py` runs the loop at `interval_hours`.
`add()` returns the existing row on a repeat add instead of stacking duplicates; `save_config()`
merges keys so unsetting one field cannot wipe the rest.

### Batch

`batch.py`. Queue of jobs with pacing, per-source budgets, CSV/JSON export, and
`recover()` which marks jobs whose process died as `interrupted` rather than leaving them
`running` forever.

### OPSEC / egress

`egress_router.py` + `opsec.py`. A proxy pool with per-source selection; a 403 or 429 from a
source burns that proxy for that host (two-strike), recorded in a SQLite ledger. Repeated burns
upsert on the live `(identity, target)` pair instead of stacking rows; expired entries are
badged by `expires_at`.

### Evidence / provenance

`evidence.py` stamps every result field with where it came from and when. The same stamps
appear in `/stream`, CLI JSON, and exported bundles, so a report can be defended field by field.

### Delivery surfaces

- **Dashboard** panes: `social` (username / email / phone tabs), `people`, `data`, `ip`,
  `graph`, `watchlist`, `batch`, `history`, `settings`.
- **CLI**: `search`, `platforms` (legacy entry), `resolve`, `watch`.
- **MCP**: `fingerprint/mcp_server.py`, stdio transport.
- **History**: SQLite (`fingerprint_history.db`), searchable from the UI.

### Packaging

`nomen_serve.pyw` + `build-release.bat`. Single instance, first free port from 8123, browser
opens when `/api/health` answers, `data/` beside the executable, `--stop`, `--port N`.
Startup probe is a 150 ms TCP connect before any HTTP (the naive version cost 28 s on Windows).

---

## 3. Limits — with the reason

| # | Limit | Symptom | Cause |
|---|---|---|---|
| L1 | Phone lane is a placeholder | phone tab returns ~1 row, 0 hits | `checkers/phone.py` has no external source wired |
| L2 | Tier 2 platforms need a browser | Instagram, TikTok, LinkedIn, Facebook return misses | `checkers/tier2.py` uses Playwright; not bundled in the exe |
| L3 | MCP is stdio only | cannot attach a remote client | `mcp_server.py` implements stdio transport only |
| L4 | crt.sh is slow on big domains | origin hunt takes 30–90 s | no local cache; one live query per run |
| L5 | Login-walled sources report `Unreliable` | a real account shows as unverifiable | by design: an identical taken/control response means no signal |
| L6 | Egress proxies are opt-in | traffic goes direct unless configured | `client.py` only uses the router when `set_default_router()` was called |
| L7 | Scheduler needs a channel | interval set but nothing fires | `scheduler.py` starts only when `interval_hours > 0` **and** a channel is configured |
| L8 | Some probes are intermittent | adobe / mailru occasionally `ambiguous` | upstream CSRF and bot walls change without notice |
| L9 | Unsigned binaries | SmartScreen warns on first run | no code-signing certificate |
| L10 | Graph nodes capped per result | large graphs look truncated | `app.js` slices derived keys to 10 per result; `graph.neighbours()` clamps `limit` to 500 |
| L11 | Datacenter egress is blocked by some targets | 403 on every request from a VPS | target-side WAF policy, not a Nomen bug |

---

## 4. How to add a feature

### 4a. Add a platform (username lane)

1. Add a `Platform(...)` entry to `PLATFORMS` in `fingerprint/registry.py`: `id`, `name`,
   `url_pattern`, `category`, `check_method`, `api_endpoint` (if any), `rate_limit`, `tier`,
   `fields`.
2. If `check_method="http"`, the generic checker handles it — nothing else to write.
3. If it needs parsing, create `fingerprint/checkers/<id>.py` subclassing
   `AbstractBaseChecker`, and register it with `register_checker(...)`.
4. Add the platform to the docs table and to `tests/test_identity_lane.py` expectations.
5. Prove it with a real lookup **and** a known-free control handle in the same run. If the two
   responses look identical, do not ship the platform — retire it.

### 4b. Add a new query type

1. `fingerprint/checkers/<type>.py` — return `list[SearchResult]` with real fields.
2. `fingerprint/searcher.py` — map the type name (and any aliases) to the checker.
3. `fingerprint/web/app.py` — one route that streams results the same way as the others.
4. `dashboard.html` — a `data-pane="<type>"` pane plus a `data-tab` if it belongs under
   Social; wire the nav item.
5. `app.js` — form handler and renderer, reusing `faviconUrl` and the existing card layout.
6. `tests/test_<type>_lane.py` — asserts over the parse path, with a fixture for the
   taken/control pair.
7. `cli.py` — accept the new `--query-type` value.

### 4c. Add a background lane (batch-like)

Follow `docs/AGENT_CONTRACTS_ROUND2.md`: one writer per file per lane, no shared-file edits
across lanes. A lane usually means one new module + one test file + a small route + a UI block.

### 4d. Rules that keep this codebase honest

- A tool returning success is not evidence the task worked — read the output back and assert
  the values you publish.
- A negative result needs a control run immediately before and after, or it is not reported.
- Retire lying probes instead of patching dead endpoints.
- Every new non-trivial branch leaves one assert-based test behind. No test framework.

---

## 5. How to fix each limit

**L1 — Phone lane.** Wire one real source, then a second for differential. Cheapest real
signal: carrier/MSISDN validity via `phonenumbers` (already a dependency) for format, region
and line type — useful but not "account exists". For account existence, the only honest public
signal is a messaging app lookup (WhatsApp `wa.me` DOM diff, Telegram `t.me` page diff), which
needs a browser and tolerates a slow pace. Build it as a probe module under
`checkers/phone_probes/` with the same taken/control discipline as email; a probe whose two
responses are identical gets retired. Keep the tab honest: format intelligence now, existence
only when a real source is wired.

**L2 — Tier 2 platforms.** Three options, in cost order:
1. Ship a second "browser edition" build that includes Playwright + Chromium (~180 MB more),
   and mark those four platforms unavailable in the slim build. Detect at runtime
   (`import playwright`) and badge the platform instead of silently failing.
2. Move those checks to an optional first-run download that installs Chromium into `data/`.
3. Replace them with any public JSON endpoint that exists — cheapest, but most of those four
   have none that is unauthenticated.
Whichever path: the UI must say "needs browser edition", never "no profile found".

**L3 — MCP transport.** Add SSE/HTTP transport next to stdio in `mcp_server.py` (the MCP SDK
ships both). Keep stdio as default; expose `--transport sse --port N`. Update
`tests/test_mcp_server.py` with a transport-negotiation assert.

**L4 — crt.sh.** Cache responses in SQLite keyed by domain with a 24 h TTL, serve stale on
error, and run the enumeration in the job queue instead of inline. Expect origin hunts to drop
from ~60 s to ~2 s on repeat queries.

**L5 — Login-walled sources.** Not a bug. Keep them out of the hit count and out of the
denominator; state them in `excluded` with the reason. The only upgrade is a legitimate
session cookie the user supplies themselves (that is what `auth_linkedin.py` does for LinkedIn).

**L6 — Egress routing.** Make the router the default path: `client.py` should consult
`egress_router.pick()` on every outbound call when a pool is configured, with a visible badge
in Settings showing "direct" vs "via proxy". Today it is opt-in, so a configured pool can sit
unused.

**L7 — Scheduler.** Surface the requirement in the UI: if `interval_hours > 0` and no channel
is configured, the Settings pane should say exactly that instead of appearing armed. Optionally
allow a local-only channel (write diffs to `data/alerts.jsonl`) so scheduling works with zero
setup.

**L8 — Intermittent probes.** Run each probe twice with a short delay and treat disagreement as
`ambiguous` rather than a verdict; log the upstream status so a dead endpoint is visible in one
place. Do not silently retry forever — that is how a probe becomes a rate-limit victim.

**L9 — Signing.** Buy a code-signing certificate, or publish the folder build as the primary
download with the notice already in `README.txt`. The zip triggers SmartScreen far less than
the single-file exe.

**L10 — Graph cap.** Keep the cap, make it explicit: render "10 of N — show all" as an
expandable action that renders into a canvas instead of the DOM. The server already accepts a
larger `limit`, so only the client side needs the control.

**L11 — Blocked egress.** Not fixable inside Nomen. Document it: residential or mobile egress
for aggressive targets, and slow pacing (≤10 probes per IP, 45–60 s apart, stop on first 403).

---

## 6. Verification and release checklist

```bash
# tests: 13 files, assert-based, no framework
for t in tests/test_*.py; do PYTHONPATH= py -3.12 "$t" || echo "FAIL $t"; done

# smoke the dashboard
py -3.12 -m fingerprint.web.app --host 127.0.0.1 --port 8123
curl -s localhost:8123/api/health     # {"status":"ok"}
```

Release:

1. `build-release.bat` — stops any running instance (a live exe locks `dist\*.exe` and
   PyInstaller then dies with `PermissionError`), rebuilds both artifacts with the icon, zips.
2. Copy artifacts into `Packaged App/`, update `README.txt` if behaviour changed.
3. Run the folder exe from a clean extract: page 200, `/api/health` ok, `data/` beside it,
   `--stop` closes the port.
4. Commit, push, then `gh release create vX.Y.Z --notes-file <notes> <assets>` with SHA-256 of
   both binaries in the notes.
5. Grep the tree for personal email and phone patterns **before** the first push of any new
   repo — a public repo force-push does not purge dangling objects; only deleting the repo does.

---

## 7. What "done" means here

A feature is done when: it returns real fields (not template text), a control run proves the
verdict, the failure mode is visible instead of silent, one assert-based test covers the parse
path, and the pane says the same thing as the CLI JSON.
