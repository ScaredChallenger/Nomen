# Capability expansion — all five tiers (2026-12-01)

Built by seven delegated lanes against `docs/AGENT_CONTRACTS.md`, then verified and
integrated here. 206 asserts across eight suites, all passing.

## What now exists

### Entity graph (tier 1)
`fingerprint/graph.py`, SQLite `data/graph.db`. Every streamed hit becomes a node plus an
edge carrying the source that justified it. Kinds: username, email, phone, name, domain,
ip, url, platform, asn. Relations: `account_on`, `same_person`, `similar_handle`,
`resolves_to`, `announced_by`, `owned_by`, `located_near`, `registered_by`, `mentions`.

- Ingestion is hooked into the search stream behind `graph_enabled` (Settings).
- REST: `GET /api/graph/stats|recent|node/{id}|export`, `DELETE /api/graph`.
- UI: **Graph** pane, node chips coloured by kind, click → neighbourhood + next-pivot buttons
  that pre-fill the right pane.
- Misses create nothing: absence is not a relationship.

### Watchlist + diff (tier 1)
`fingerprint/watchlist.py`, `data/watchlist.db`. Additive migration brings an older database
up to the current columns. Add is idempotent per (query, type). Snapshots are canonical JSON +
sha256; diffs are `added` / `removed` / `changed`.
REST: `/api/watchlist`, `POST /api/watchlist`, `DELETE /{id}`, `POST /{id}/run`, `POST /run`,
`GET /{id}/history`. UI: **Watchlist** pane with run/history/remove and a diff card.

### Identity bridges (tier 1)
`fingerprint/sources/pgp.py` (HKP: keys.openpgp.org → keyserver.ubuntu.com),
`github_people.py` (API with HTML fallback on 403), `orgchart.py` (PGP UIDs + GitHub org
members, `role_hint`, explicit gaps). REST: `/api/sources/pgp|github|orgchart`.

### Infrastructure (tier 2)
`crtsh.py` (CT subdomains, 25s timeout, truncated flag), `favicon.py` (pure-Python mmh3_32,
verified bit-for-bit against the reference library, Shodan query string), `tls_cluster.py`
(stdlib ASN.1 parser for CN/issuer/SAN/validity + similarity), `netblock.py` (WHOIS CIDR or
NetRange, bounded PTR sweep), `mail_dns.py` (MX/SPF/DMARC/DKIM under a time budget).
REST: `/api/sources/crtsh|favicon|tls|netblock|mail`. UI: buttons on the Data pane.

### Social-engineering support and scoring (tier 3)
`email_patterns.py` (12 frequency-ranked patterns, MX/provider, catch-all only when actually
measured), `scoring.py` (weighted 0-100, verdict plus a **confidence** field and
`measured_signals`, so a thin scraped profile cannot masquerade as a sockpuppet verdict).
REST: `/api/sources/patterns|trust`. Trust enriches GitHub from the API because the HTML
checker carries no `created_at`/followers.

### OPSEC egress (tier 4)
`fingerprint/opsec.py`: proxy pool from `data/egress.json`, burns in `data/opsec.db` with TTL,
`pick(source)` by tag, `leak_warning(source)`. REST: `/api/opsec/status|leak`,
`POST /api/opsec/burn`, `DELETE /api/opsec/burn/{id}`. UI: an OPSEC block in Settings showing
pool size, active burns, a leak-risk badge and clearable burn rows. The module never contacts
a proxy; wiring proxies into outbound requests is a deliberate follow-up.

### Workflow glue (tier 5)
- `fingerprint/report.py`: reproducible zip (`report.json`, `report.md`, `manifest.sha256`),
  `verify_bundle()` detects tampering.
- `fingerprint/nomen_cli.py`: `resolve` (table or `--json`) and `watch` subcommands, exit 0/1/2.
- `fingerprint/mcp_server.py`: dependency-free MCP stdio server with `nomen_resolve`,
  `nomen_graph_neighbours`, `nomen_watchlist_add`, `nomen_watchlist_run`.
- `fingerprint/provenance.py`: value + source + confidence + stale-after, for exports.

## Bugs found during integration (mine, not the lanes')

| Symptom | Cause | Fix |
|---|---|---|
| Watchlist run → `no such column: sha256` | the code's snapshot schema differed from an older on-disk DB, and the first migration listed the wrong columns | migration rewritten to the module's real columns; junk DB from agent probes removed |
| Adding a target twice stacked duplicates | `add()` always inserted | idempotent per (query, type), returns `existing: true` |
| `8.8.8.8` netblock = `/32`, nothing to sweep | ARIN rejects the `n +<ip>` query form and answers "No match" | bare IP for every RIR; `NetRange` parsed when no CIDR line exists |
| IP card netblock empty | same WHOIS payload bug in `checkers/ip.py` | same fix |
| `trust` scored a 14-year-old GitHub account as a sockpuppet | HTML-scraped profile has no age/followers; scorer treated missing data as bad data | scorer reads `followers` or `followers_count`, reports `confidence` and `measured_signals`; endpoint enriches from the GitHub API (octocat now 73 / likely_real / high) |
| Mail chain took 22s | 8 DKIM selectors × 5s resolver timeout | 2.5s per TXT, 4s total DKIM budget, gap recorded when the budget stops the sweep |
| `graph.node_id("Email", ...)` raised | kind compared case-sensitively | kind normalised; no second namespace |
| History DB existed twice | old CWD-relative file | 98 orphan rows folded into the canonical DB, old file parked as `.orphaned-2026-12-01` |

## Verification

- `tests/test_core.py` 26, `test_identity_lane` 24, `test_infra_lane` 22, `test_se_lane` 34,
  `test_opsec` 29, `test_watchlist` 27, `test_workflow_lane` 16, `test_mcp_server` 28.
  Every suite exits 0.
- Live: crt.sh `github.com` 1238 certs; favicon mmh3 `-640077903`; TLS serial
  `3e1d6026…`; PGP `gnupg.org` 3+ UIDs; org chart 6 people; watchlist baseline then a real
  diff (`gamejolt` removed, `deviantart` changed); graph 31 nodes after a sweep.
- UI pass: Graph / Watchlist / Data infra / People org chart / Settings OPSEC all render,
  zero console errors, light mode clean.

## Deliberate limits

- Proxies are configured but not yet applied to outbound requests (OPSEC module is read-only).
- crt.sh is slow by nature; the card can take ~20s on large domains.
- No bulk scanning anywhere: DNS, WHOIS, CT and HTTP GET only.
- MCP server is stdio only; no SSE/HTTP transport.
