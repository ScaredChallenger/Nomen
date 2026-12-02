# Round 2 capability lanes — build, integration and verification

Five lanes were built by subagents to `docs/AGENT_CONTRACTS_ROUND2.md` (file ownership per lane)
and integrated here. Everything below was re-verified by the integrator, not taken on report.

## What shipped

| Lane | Module | What it does | Wired into |
|---|---|---|---|
| A | `fingerprint/origin.py` | CT subdomains → probe apex + candidates for favicon, leaf cert, DNS, /24; score against apex with reasons; cluster by favicon/cert/24; CDN flag; budget + host caps | `GET /api/origin`, **Hunt origin** button on the Data pane |
| B | `fingerprint/egress_router.py`, `fingerprint/client.py` | Per-source proxy selection, two-strike burn detection on 403/429, `last_egress`, `set_default_router()` | Installed at app import; proxy pool CRUD in the OPSEC panel |
| C | `fingerprint/batch.py` | Paced queue over the Searcher, SQLite job store, per-item results, cancel, CSV export, 200-item cap | `POST/GET /api/batch…`, **Batch** pane |
| D | `fingerprint/alerts.py`, `fingerprint/watcher.py` | Diff → ntfy/webhook, dedupe by diff hash, dry-run, CLI loop | Settings block (switch, ntfy topic, webhook) + `GET/PUT /api/alerts` |
| E | `fingerprint/evidence.py` | Per-field receipt: source, confidence, fetch time, stale window; stale marking; bundle passthrough | Every `/stream` result, CLI JSON, evidence bundle, stream-row badge with hover detail |

## Integrator fixes (found by checking, not by reading reports)

1. **crt.sh is unreliable** (502/timeout seen live twice). Lane A returned zero hosts when it failed.
   Added one retry, then a documented fallback: apex certificate SANs plus common hostnames
   (`www, api, mail, dev, staging, admin, cdn, static, app, portal`), a `degraded` flag, and the
   reason in `gaps`. `checked` now counts the apex, so a degraded hunt no longer reports "0 checked".
2. **Socks proxies were broken**: httpx needs `socksio`. Installed it (Tor is socks5, so this
   matters). Proven by control: with `socks5://127.0.0.1:9` tagged `github`, the GitHub checker
   failed; after removal it returned 200.
3. **Proxy pool was write-only**: nothing could add or remove a proxy, and the router was built
   once at import. Added `add_proxy` / `remove_proxy` / `reload` to `EgressManager`, a router
   `reload()`, `/api/opsec/proxies` (GET/POST/DELETE), and the pool form in the OPSEC panel.
4. **Provenance reached the bundle but not the CLI JSON.** Both are stamped now (5 fields on a
   live GitHub entity, in stdout and in `report.json` inside the zip).
5. **JS syntax error** in the batch row builder (mixed quotes) caught by `node --check`.
6. **Tests rewritten to the real contracts** where behaviour deliberately improved:
   origin (`degraded` key, apex counted, fallback hosts), watchlist (`add` returns `existing`),
   opsec burns (upsert instead of duplicate rows).

## Verification (integrator-run)

- Lane suites, then the full suite: **13 files, 400+ asserts, all exit 0** (see
  `docs/FUNCTIONAL_PASS_2026-12.md` for totals).
- Live, through the running app on `127.0.0.1:8123`:
  - origin on `example.com` → `www` scored 11/11 with every reason listed; `gnupg.org` degraded
    run still produced candidates from the fallback list.
  - batch job `8.8.8.8` + `1.1.1.1` → `done 2/2, hits 2`, CSV exported with the profile JSON.
  - alerts: toggle + topic saved through the UI, read back from `/api/alerts`.
  - provenance: stream rows carry a confidence badge, hover lists source and fetch time.
- Browser pass: no page errors; the only console noise is gstatic favicon 404 for platforms whose
  host guess is wrong (cosmetic, pre-existing).

## Known limits (stated, not hidden)

- Burns are recorded and visible but are **not enforced**: a burned `direct` identity does not yet
  skip the request. Enforcement belongs in the searcher, where it can report "not attempted".
- Origin's CDN detection is heuristic: PTR lookups are often empty, so a Cloudflare-fronted host
  can still score as direct.
- Batch runs inside the web process; a server restart drops queued jobs (finished jobs persist).
- Alerts need a scheduler to be continuous: `python -m fingerprint.watcher --interval 3600` is the
  loop, and nothing starts it automatically yet.
