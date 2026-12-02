# Functional pass — bugs found by actually using it (2026-12-02)

Method: every extended endpoint called with real input, then a browser pass clicking every new
control, then CLI/MCP/bundle runs checked for exit code, stdout purity and stderr noise.

## The big one: every handler was bound twice

`{% block extra_scripts %}` had been placed **inside** `{% block content %}`. Jinja renders a
nested block where it is defined *and* again at the parent's placeholder, so the page shipped
two `panes.js` and two `extended.js` tags (verified: `panes.js?v=2` ×2, `extended.js?v=1` ×2).

Consequences, all observed: every `addEventListener` ran twice, so
- the Settings switches toggled twice per click and appeared dead (graph toggle true → true),
- People / Address / IP / Data forms issued **two** searches per click,
- history chips and graph pivots double-fired.

Fix: block moved to template top level; the page now serves one tag each (`panes.js?v=3`,
`extended.js?v=2`). Re-verified: graph switch true → false → saved to server (`graph_enabled:
false`) → restored true; theme toggle flips with a single click.

## Other defects fixed in this pass

| Symptom | Cause | Fix |
|---|---|---|
| `GET /api/sources/github?org=…` took 28.6s | 50 members enriched serially, one HTTP call each | `asyncio.gather` with a semaphore of 8, enrichment capped at 25, `enriched` reported. Now 6.4s |
| Netblock card rejected `example.org` | endpoint expected a literal IP; after adding hostname support it raised `NameError: asyncio` because the import had been pruned as unused | hostname resolved via `socket.gethostbyname`; `asyncio` import restored. `example.org` → `172.66.157.237`, `172.64.0.0/13` |
| Trust card said "likely_sockpuppet" for an account that does not exist | scorer ran on an empty profile | endpoint returns `exists:false, score:null` with a plain note instead of a verdict |
| CLI and MCP wrote `Exception ignored … Event loop is closed` to stderr on every run | Tier 2 platforms launch Playwright/Chromium and nothing closed it | `tier2.shutdown_browser()` added; called by the CLI `finally`, the MCP resolve wrapper and a FastAPI shutdown hook. CLI stderr now 0 bytes, MCP 65 bytes (log line only) |
| Playwright import slowed every CLI start | imported at module scope in `tier2.py` | imported inside `_get_browser()` |
| Mail chain took 10-22s | 8 DKIM selectors each waiting the full TXT timeout | 2.5s per TXT + 4s total DKIM budget, gap recorded when the budget stops it |
| Graph pane pushed its pivot buttons below the fold | edges listed before controls, unbounded | pivots first, edges capped at 10 with a remainder count, chip strip capped at 200px |
| No way to turn the graph off from the UI | `graph_enabled` existed only in the API | "Save findings to the graph" switch wired to `PUT /api/settings`; verified a sweep while disabled adds no nodes (31 → 31), re-enabling adds them (31 → 36) |
| No way to record a burn from the UI | OPSEC pane was read-only | identity/target/TTL form; verified "Burned proxy-a on example.org until …" and the row appears |
| Duplicate watchlist rows | rows added before dedupe existed | duplicates removed; `add()` has been idempotent since |

## Verification after the fixes

- Endpoint sweep: 28 routes, all 200, no `error` key except the intentional ones.
- CLI: `nomen_cli resolve octocat --json` exit 0, pure JSON on stdout, stderr 0 bytes,
  24 hits / 41 sources; `--out` bundle written and `verify_bundle` returns ok, a tampered copy
  returns `ok: false, mismatches: ['report.json']`.
- MCP: initialize / tools-list / graph neighbours / watchlist add / resolve all answered over
  stdio; stdout carried protocol frames only.
- Browser: Settings, Graph, Watchlist, Data-infra, People-org all exercised with zero console
  or page errors; both themes render (body background `rgb(6,7,10)` dark, `rgb(244,245,248)` light).
- Suite: 8 files, 206 asserts, all exit 0.


## OPSEC follow-up (asked after the first pass)

The screenshot showed two identical `proxy-a / example.org` rows. Two real defects:

1. **Duplicates.** `record_burn` always inserted. It now upserts on the live
   `(identity, target)` pair: re-recording refreshes reason and expiry, returns the same id with
   `updated: true`, and leaves cleared rows alone for the audit trail. Existing duplicate rows
   were collapsed. Verified in the UI: two clicks on Record burn with the same pair left the
   table at 2 rows.
2. **No expiry state in the table.** Rows show an `active` or `expired` badge, computed from
   `expires_at`; a burn recorded with TTL 0 renders as expired immediately. Targets are rendered
   in a non-uppercase badge (they are data, not a label).

`tests/test_opsec.py` was updated to the new contract (re-record updates instead of stacking,
separate pairs still get separate rows): 31 asserts, exit 0.

Suite after this change: 8 files, 208 asserts, all exit 0.


## Round 2 (origin hunt, egress routing, batch, alerts, provenance)

Five lanes built by subagents against `docs/AGENT_CONTRACTS_ROUND2.md`, then verified and fixed
here. Full write-up: `docs/CAPABILITY_ROUND2_2026-12.md`.

Integrator fixes: crt.sh failure now degrades instead of emptying the hunt (retry, SAN + common
host fallback, `degraded` flag, apex counted in `checked`); `socksio` installed so socks5 proxies
work (proven with a dead socks proxy as the control); proxy pool gained add/remove/reload plus
`/api/opsec/proxies` and a UI form; provenance stamped into CLI JSON as well as the bundle;
a mixed-quote syntax error in the batch row builder; watcher now closes Chromium; tests aligned
to the improved contracts (burn upsert, watchlist dedupe, origin degraded path).

Full suite after round 2: **13 files, 432 asserts, all exit 0**. Live routes all 200
(`/api/origin`, `/api/batch`, `/api/batch/{id}`, `/api/batch/{id}/export`, `/api/alerts`,
`/api/alerts/test`, `/api/opsec/proxies`).

Known limits: burns are recorded and visible but not enforced; origin CDN detection is heuristic
(PTR is often empty); batch jobs do not survive a server restart; the alert loop needs an external
scheduler (`python -m fingerprint.watcher --interval 3600`).


## Bug-hunt pass (2026-12-02, after round 2)

Adversarial sweep of all 38 routes plus per-pane browser pass. Fixes applied:

- **origin accepted an empty / junk / URL domain** — empty resolved to local loopback
  (`fe80::`), junk produced garbage candidates. `hunt` now normalizes (lowercase, strip
  trailing dot, URL→host) and raises `ValueError` for empty or non-hostname input.
- **batch accepted any `query_type`** — `submit` now validates against an allowlist.
- **`/api/batch/{id}` returned `null`** for an unknown job, which crashed the UI
  (`null.error`). Now 404 with `{"error": "unknown job_id"}`; frontend guards the null.
- **alerts `save_config` accepted junk** (`ntfy_topic: 123`, `webhook_url: "not a url"`) and
  would have fired `notify()` at garbage; it now coerces, validates (topic charset or http(s)
  URL, webhook http(s)), merges instead of overwriting, and keeps `None` for empty channels.
- **favicon noise**: the "Connecting" placeholder (`id "…"`) and the aggregate cards (`domain`,
  `email`, `people`, `phone`, `address`, `ip_lookup`) fetched a fake `example.com` / `….com`
  favicon; `itch.io` was guessed as `itchio.com`. Those now skip the image, and `itch.io` is
  mapped correctly.
- cleared the demo burn rows the UI pass left behind.

Remaining 404s are gstatic failing to resolve a handful of real hostnames (flipboard, pixiv) —
upstream, cosmetic, handled by the onerror fallback. Theme toggle confirmed: dark class is
removed for light (`:not(.dark)` selectors), screenshot captured.


## Watchlist snapshot migration (2026-12-02)

The user's own watchlist threw `IntegrityError: NOT NULL constraint failed: snapshots.hits`.

Root cause: the live `data/watchlist.db` was written by an earlier build whose `snapshots`
table held the *run* fields (`hits`, `total`, `first_run`, `changes`, `payload_sha`) as
`NOT NULL` with no default, keyed on an autoincrement `id`, and had no foreign key. The current
code inserts only `(target_id, payload, sha256, created_at, run_at)`, so every run died. The
`ALTER TABLE … ADD COLUMN` migration only *added* the new columns; it never rebuilt the table,
so the stale NOT NULL columns stayed.

Fix: `_migrate_snapshots()` detects the legacy `payload_sha` column and rebuilds `snapshots`
into the current one-row-per-target shape, keeping the latest payload per target that still
exists (orphan snapshots are dropped) and discarding nothing of value — run history lives in
the `runs` table. `run_target`/`run_all` also now close the tier-2 Chromium browser so the web
process does not leak one per run and one-shot callers stop printing `Event loop is closed`.

Verified live: after migration, the failing target ran clean (`hits 10/41`, snapshot written,
`last_run` set) and the browser "Run all" pane shows `2 changed, octocat +24/-0/~0` with no red
error and no console/page errors.


## Gap closure + polish (2026-12-02)

Three gaps closed, five polish items done.

**Gaps**
1. **Burn enforcement** — the web search path built its own `FingerprintClient` and so bypassed
   the default egress router entirely; burns were recorded but never honoured. Both the app and
   CLI now use `new_client()`, the searcher derives each platform's host and skips a burned
   source with `egress burned — skipped`, and burns are keyed on the *source tag* (so a 403 on
   `api.github.com` also stops a later probe at `github.com`). Verified live: a burn on
   `direct/github` made the github checker return `exists=False, error="egress burned — skipped"`.
2. **Batch survives restarts** — `recover()` runs at import and flips jobs left `running`/`queued`
   by a dead process to `interrupted`; `retry(job_id)` requeues errored/cancelled items of a
   finished job and re-runs them. `/api/batch/{id}/retry` + a "Retry failed" button wired.
3. **Alert scheduler** — `fingerprint/scheduler.py` runs the watch loop on an interval inside the
   app; started/stopped from `GET/PUT /api/alerts` (`interval_hours`, 0 = off) and on shutdown.
   It only sweeps while alerts are enabled with a channel. Verified: interval 6 → `running true`,
   0 → `running false`.

**Polish**
- Evidence bundle export from the UI (`GET /api/bundle` → reproducible zip; Bundle button on the
  search bar).
- Provenance confidence badge on grid cards as well as the stream list.
- Checker errors prettified (`rate limited`, `blocked (403)`, `endpoint gone`, `timeout`,
  `source error`, `egress burned — skipped`) with the raw string kept as the tooltip.
- Batch retry for failed items.
- Favicon now via DuckDuckGo `ip3` (a default icon instead of a 404), the connecting placeholder
  and aggregate cards skip the image, and `itch.io` is mapped correctly.

Favicon source now Google s2 primary (a default icon for nearly every domain, no 404 on
behance/substack/instagram), with the one known gstatic miss (`flipboard.com`) routed to
DuckDuckGo. Verified zero HTTP >=400 on a full username search.
