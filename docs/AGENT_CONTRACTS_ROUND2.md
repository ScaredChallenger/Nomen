# Round 2 agent contracts — five capability lanes

Repo `F:/Claude Projects/Fingerprints`. Windows, git-bash, python `py -3.12`.
A live server may run on `127.0.0.1:8123`; never kill or reconfigure it. If you need a server,
use port 8150+ and kill only your own PID.

Read this whole file before writing code. The rules from `docs/AGENT_CONTRACTS.md` still apply:
stdlib first (`httpx` and `dnspython` are installed), keyless sources, fail-soft dicts, no
`print` in library code, type hints, no new runtime dependencies, comments only for the
non-obvious *why*.

## File ownership (hard)

| Lane | You may create / modify | You must not touch |
|---|---|---|
| A origin | `fingerprint/origin.py`, `tests/test_origin.py` | everything else |
| B egress | `fingerprint/client.py` (exclusive), `fingerprint/egress_router.py`, `tests/test_egress.py` | everything else |
| C batch | `fingerprint/batch.py`, `tests/test_batch.py` | everything else |
| D alerts | `fingerprint/alerts.py`, `fingerprint/watcher.py`, `tests/test_alerts.py` | everything else |
| E evidence | `fingerprint/evidence.py`, `tests/test_evidence.py` | everything else |

Never edit `registry.py`, `searcher.py`, `web/**`, `checkers/**`, `cli.py`, templates, static,
existing docs, or another lane's files. The integrator wires every module into the app.

## Proof requirements

Every lane ships `tests/test_<lane>.py` with assert + a `check(label, cond, detail)` helper,
exits 0, and you paste its real output plus at least one real live result in your summary.
Run: `PYTHONPATH= py -3.12 tests/test_<lane>.py`. Claims without pasted output are rejected.

---

## Lane A — origin hunt composite (`fingerprint/origin.py`)

Reuses `fingerprint/sources/crtsh.py`, `favicon.py`, `tls_cluster.py` (read-only imports).

```python
async def hunt(
    domain: str,
    max_hosts: int = 20,
    budget_s: float = 45.0,
    concurrency: int = 4,
) -> dict
```

Returns:

```python
{
  "domain": str,
  "apex": {"ips": [str], "favicon_mmh3": int | None,
           "cert": {"sha256","serial","cn","issuer","sans"} | None},
  "candidates": [
    {"host": str, "ips": [str], "favicon_mmh3": int | None,
     "cert": {"sha256","serial","cn","issuer"} | None,
     "cdn": bool, "cdn_name": str | None,
     "score": int, "reasons": [str]}
  ],
  "clusters": [{"key": str, "value": str, "hosts": [str]}],
  "checked": int, "skipped": [str], "gaps": [str],
  "source": "crt.sh+favicon+tls", "fetched_at": iso8601,
}
```

Rules:
- Host list from `crtsh.subdomains(domain, limit=... )`, deduped, apex and `www.` handled.
- Resolve each host with `socket.getaddrinfo` inside a thread; cap by `max_hosts` and
  `budget_s`, record everything skipped in `skipped`.
- CDN detection: a small static table plus PTR/ASN hints from `socket.gethostbyaddr` hostnames.
  Known families to flag: cloudflare, akamai, cloudfront, fastly, azure, google, imperva,
  sucuri, stackpath. Do not call external geo APIs per host.
- Scoring is additive and every point must be listed in `reasons`:
  favicon matches apex +3, cert serial matches apex +3, cert CN/issuer matches apex +2,
  not behind a CDN +2, shares a /24 with an apex IP +1.
- `clusters` groups candidates by `favicon:<mmh3>`, `cert:<serial>` and `ip24:<prefix>` where at
  least two hosts share the value.
- No port scanning, no HTTP POST, no certificate pinning bypass. `gaps` explains anything that
  could not be checked.

Live check to paste: `hunt("github.com", max_hosts=8, budget_s=30)` summarised (hosts checked,
clusters found, best candidate and its reasons).

## Lane B — egress routing (`fingerprint/client.py` + `fingerprint/egress_router.py`)

Turn the OPSEC ledger into a control surface without changing the existing public API.

```python
# egress_router.py
class EgressRouter:
    def __init__(self, config_path: str | None = None, db_path: str | None = None)
    def proxy_for(self, url: str) -> str | None      # source tag from the URL host
    def note_response(self, url: str, status: int) -> dict | None
        # 403/429 twice for the same (proxy|direct, host) -> record a burn, return the burn
    def last(self) -> dict                            # {"identity","source","status","burned"}
def source_tag_for(url: str) -> str                   # "github", "reddit", hostname fallback
```

`client.py` integration:
- `FingerprintClient` gains an optional `egress: EgressRouter | None = None` argument.
- `get_raw` / `get` must route through `egress.proxy_for(url)` (httpx `proxy=` per request),
  and call `egress.note_response(url, status)` after every response.
- With no router or an empty pool, behaviour must be byte-identical to today (same signature,
  same timeouts, same retries).
- Expose `client.last_egress` (dict or None) for the UI.
- Add a module-level `set_default_router(router)` so the web app can install one; `new_client()`
  must pick it up.
- Never hardcode credentials. Read the pool from `data/egress.json` via `EgressManager`.

Tests must prove: no-pool path unchanged, proxy selection by tag, burn recorded after two 403s,
and that a single 403 does not burn. Paste the output and one live request result
(`last_egress` before/after with no pool configured).

## Lane C — batch lane (`fingerprint/batch.py`)

```python
def submit(items: list[str], query_type: str = "username", concurrency: int = 3,
           timeout: float = 15.0, pacing_s: float = 2.0) -> dict   # {"job_id", "count"}
def status(job_id: str) -> dict
    # {"job_id","state":"queued|running|done|cancelled","total","done","hits",
    #  "started_at","finished_at","items":[{"query","state","hits","total","error"}]}
def results(job_id: str) -> list[dict]     # per item: query, hits, total, results[]
def cancel(job_id: str) -> bool
def export_csv(job_id: str, path: str) -> str
def jobs(limit: int = 20) -> list[dict]
```

- SQLite `data/batch.db`, runner in an `asyncio` task inside the current loop, bounded by
  `concurrency` and `pacing_s`; cap `len(items)` at 200, dedupe, strip blanks.
- Uses `fingerprint.searcher.Searcher` read-only. Store per-item hit counts and the JSON payload.
- Cancelling marks remaining items `cancelled` and stops the current sweep.
- Never raise on a bad item; record it in `error`.
- Tests must prove submit/status/results/export on a tiny 2-item job against the live network
  (use `query_type="ip"` with `8.8.8.8`/`1.1.1.1` for speed), plus cancel behaviour with a
  mocked slow sweep. Paste real output.

## Lane D — watchlist alerts (`fingerprint/alerts.py` + `fingerprint/watcher.py`)

```python
# alerts.py
def config() -> dict          # {"ntfy_topic": str|None, "webhook_url": str|None, "enabled": bool}
def save_config(patch: dict) -> dict
def build_message(run: dict) -> str        # one short text block for one target diff
def notify(run: dict) -> dict              # {"sent": [channels], "skipped": [reasons], "error"?}
def notify_many(runs: list[dict]) -> dict

# watcher.py
async def run_once(timeout: float = 15.0) -> dict   # watchlist.run_all() + alerts, deduped
def main(argv=None) -> int                          # --once, --interval N, --dry-run
```

- Config in `data/alerts.json`; ntfy via `https://ntfy.sh/<topic>` POST, webhook via POST JSON.
- Deduplicate: remember `(target_id, payload_or_changes_hash)` in `data/alerts_state.json` so the
  same diff is not sent twice in a row.
- `--dry-run` prints the message instead of sending. No message when a run has no changes.
- Tests must cover: message shape, dedupe, dry-run, and the no-config case (skipped, not error).
  Paste output. Do not call the network in tests except one optional dry-run.

## Lane E — provenance surfacing (`fingerprint/evidence.py`)

```python
SOURCE_CONFIDENCE: dict[str, str]      # platform_id -> "high"|"medium"|"low"

def stamp_result(result: dict, fetched_at: str | None = None) -> dict
    # returns a copy of the SSE result dict plus
    # "_provenance": {"<field>": {"source","confidence","fetched_at","stale_after"}}
    # fields covered: every scalar in profile and profile.extra, plus profile_url/error
def mark_stale(payload: dict, now: str | None = None) -> dict   # adds "_stale": [field,...]
def summarise(results: list[dict]) -> dict
    # {"fields","by_confidence","stale","sources":[{"source","fields","confidence"}]}
def attach_to_bundle(entities: list[dict]) -> list[dict]        # stamped entities for report.py
```

- Confidence table: direct registries/certs `high` (`domain_data` whois/tls, `address`),
  third-party aggregators `medium` (`ip_lookup`, `spotify`, `microsoft`, `email` aggregate),
  inference `low` (`people`, `twitter_email`, handle guesses).
- Stale window: 30 days default, 7 for IP geolocation and trust scores, 365 for WHOIS/certs.
- Must handle nested dicts/lists in `extra` by stamping the parent key, not exploding the shape.
- Tests: stamping a synthetic result, `mark_stale` with an old timestamp, `summarise` counts,
  `attach_to_bundle` returning the same list length. Paste output plus one real run:
  stamp the payload of a live `github` result and show three stamped fields.

---

## Reporting format

Summary must list: files created/modified, exact test command, real output, one live result with
actual values, and what you deliberately did not implement. No claims without evidence.
