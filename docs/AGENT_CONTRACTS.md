# Agent contracts — Nomen capability expansion

Repo: `F:/Claude Projects/Fingerprints` (Windows, git-bash shell, `py -3.12`).
A server may be running on `127.0.0.1:8123`. Do not kill, restart or reconfigure it.
If you need a server, start your own on port 8124+ and kill only that PID.

## Hard rules

1. **You may create only the files assigned to you**, plus `tests/test_<yourlane>.py`.
   Never edit: `fingerprint/registry.py`, `fingerprint/searcher.py`, `fingerprint/web/**`,
   `fingerprint/checkers/**`, `fingerprint/cli.py`, `fingerprint/web/templates/**`,
   `fingerprint/web/static/**`, existing `docs/*.md`, `tests/test_core.py`.
   The integrator wires your module into the app; you do not.
2. **No new runtime dependencies.** Stdlib first (`asyncio`, `socket`, `ssl`, `sqlite3`,
   `hashlib`, `json`, `urllib`). `httpx` and `dnspython` are already installed and allowed.
   A dev-only package may be installed to cross-check an implementation (e.g. `mmh3`), but the
   shipped module must not import it.
3. **Keyless sources only.** No paid API, no token as a hard requirement. If a source can be
   rate-limited or blocked, return `{"error": "rate_limited"}` style and never raise.
4. **Record lookups only.** No port scanning, no service brute force, no password guessing,
   no SMTP message sending. DNS/WHOIS/CT/HTTP GET are the permitted primitives.
5. **Library style**: async functions for network work, plain functions otherwise. Return
   plain `dict`/`list` (JSON-serialisable). No `print` in library code. Type hints. A short
   module docstring stating what each field means and the known accuracy limits.
6. **Fail soft**: wrap each network call, return `{"error": ...}` with the exception type.
7. **Prove it works**: every module ships `tests/test_<lane>.py` using assert + a `check()`
   helper, exiting 0 on success, and you must run it and paste the output in your summary.
   Also run at least one live call against a real input and report the actual values.
8. Style: terse, comments only for non-obvious *why*. No marketing prose.

Verify command: `PYTHONPATH= py -3.12 tests/test_<lane>.py`

## Shared conventions

- Timestamps: ISO 8601 UTC strings, `datetime.now(timezone.utc).isoformat(timespec="seconds")`.
- All returned dicts may carry `"source"` (URL or service name) and `"fetched_at"`.
- Confidence vocabulary where used: `"high" | "medium" | "low"`.
- User-Agent for outbound HTTP: `"Nomen/0.1 (self-hosted identity intelligence)"`.
- Pagination/limits always have a default and a hard cap.

## Lane files and signatures

### Lane A — identity bridges (`fingerprint/sources/pgp.py`, `github_people.py`, `orgchart.py`)

```python
# pgp.py — HKP keyservers (keys.openpgp.org, keyserver.ubuntu.com)
async def by_name(name: str, limit: int = 20) -> dict
    # {"uids": [{"uid": str, "emails": [str], "key_id": str, "source": str}],
    #  "emails": [str], "source": str}
async def by_domain(domain: str, limit: int = 50) -> dict   # same shape
# github_people.py — api.github.com, handle 403 as rate_limited with HTML fallback
async def search_name(name: str, limit: int = 10) -> dict
    # {"users": [{"login","name","company","location","blog","email","created_at","html_url"}]}
async def org_members(org: str, limit: int = 50) -> dict
async def commit_emails(login: str, limit: int = 20) -> dict  # {"emails": [str]}
# orgchart.py — combine the two (+ pgp.by_domain) into probable staff
async def build(domain: str, github_org: str | None = None) -> dict
    # {"people": [{"name","handle","role_hint","emails":[...],"sources":[...]}],
    #  "count": int, "gaps": [str]}
```
`role_hint` is inferred (engineering/security/founder/unknown) from bio, company field,
GitHub org role or UID comment. Never invent a person: every entry needs a `sources` list.

### Lane B — infrastructure (`fingerprint/sources/crtsh.py`, `favicon.py`, `tls_cluster.py`, `netblock.py`, `mail_dns.py`)

```python
# crtsh.py
async def subdomains(domain: str, limit: int = 300) -> dict
    # {"subdomains": [str], "certificates": int, "source": "crt.sh", "truncated": bool}
# favicon.py
def mmh3_32(data: bytes) -> int          # pure-python MurmurHash3 x86_32
def shodan_query(mmh3_value: int) -> str # 'http.favicon.hash:<signed int>'
async def fingerprint(target: str) -> dict
    # {"url","sha256","mmh3","shodan_query","content_type","bytes"}
# tls_cluster.py
async def cert_fingerprint(host: str, port: int = 443) -> dict
    # {"sha256","serial","cn","issuer","sans":[...],"not_before","not_after","error"?}
def similarity(a: dict, b: dict) -> float   # 0..1
# netblock.py — WHOIS CIDR + bounded PTR sweep, no port scans
async def neighbours(ip: str, limit: int = 32, budget_s: float = 8.0) -> dict
    # {"cidr","ip","resolved":[{"ip","ptr"}],"checked":int,"source"}
# mail_dns.py
async def mail_chain(domain: str) -> dict
    # {"mx":[str],"spf":str|None,"dmarc":str|None,"provider":"google|microsoft|other|unknown",
    #  "dkim_found":[str],"gaps":[str]}
```
mmh3 must match the reference library bit for bit; verify with `pip install mmh3` in a
throwaway check, then remove the import from shipped code.

### Lane C — SE support + scoring (`fingerprint/sources/email_patterns.py`, `fingerprint/scoring.py`)

```python
# email_patterns.py
def patterns(first: str, last: str, domain: str) -> list[str]   # ranked, deduped, max 12
async def domain_profile(domain: str) -> dict
    # {"mx":[...],"provider":str,"catch_all":"unknown|likely|unlikely",
    #  "verify_supported": bool, "gaps":[str]}
async def propose(first: str, last: str, domain: str) -> dict
    # {"patterns":[{"address","rank"}],"domain":{...},"verified":False,
    #  "note":"addresses are candidates, not confirmed mailboxes"}
# scoring.py
def trust_score(profile: dict) -> dict
    # {"score":0-100,"verdict":"likely_real|mixed|likely_sockpuppet",
    #  "signals":{"account_age_days":..,"has_avatar":..,"bio_len":..,"followers":..,
    #             "cross_platform":..},"reasoning":[str]}
```
Catch-all must never be claimed as verified. No SMTP message sending; a TCP 25 RCPT probe is
allowed only if it completes within 6 seconds, and the result must be reported as
`unknown` if the port is filtered.

### Lane D — OPSEC egress (`fingerprint/opsec.py`)

```python
class EgressManager:
    def __init__(self, db_path: str | None = None, config_path: str | None = None)
    def status(self) -> dict            # {"proxies": n, "burns": n, "active": {...}}
    def pick(self, source: str) -> dict # {"proxy": "socks5://..."|None, "reason": str}
    def record_burn(self, identity: str, target: str, reason: str, ttl_hours: int = 24) -> dict
    def is_burned(self, identity: str, target: str) -> bool
    def burns(self, limit: int = 100) -> list[dict]
    def clear_burn(self, burn_id: int) -> bool
def leak_warning(source: str) -> dict
    # {"source","sees":["client_ip","user_agent"],"risk":"low|medium|high","note"}
```
SQLite at `data/opsec.db`, proxies from `data/egress.json` (`{"proxies":[{"url","label","source_tags":[...]}]}`),
both created on demand. Default when no proxies configured: `pick()` returns `{"proxy": None, "reason": "no pool"}`.
Burn TTL must be honoured (expired burns stop counting). No proxy is ever contacted by this module.

### Lane E — watchlist (`fingerprint/watchlist.py`)

```python
def add(query: str, query_type: str = "username") -> dict
def remove(target_id: int) -> bool
def targets() -> list[dict]                       # id, query, query_type, added_at, last_run
def snapshot(target_id: int) -> dict | None
async def run_target(target_id: int, timeout: float = 15.0) -> dict
    # {"target_id","query","run_at","hits","total","changes":{"added":[str],"removed":[str],
    #  "changed":[str]},"first_run":bool}
async def run_all(timeout: float = 15.0) -> dict  # {"runs":[...],"changed":int}
def history(target_id: int, limit: int = 20) -> list[dict]
```
SQLite `data/watchlist.db`. Use `fingerprint.searcher.Searcher` and
`fingerprint.registry.get_checker_class` (read-only imports). Snapshot payload: a stable
JSON of `{platform_id: {exists, sorted(profile fields)}}` so diffs are deterministic;
store its sha256 and the payload. Never restart the web server.

### Lane F — evidence bundle + resolver CLI (`fingerprint/report.py`, `fingerprint/nomen_cli.py`)

```python
# report.py
def build_bundle(out_path: str, title: str, entities: list[dict], notes: str = "") -> str
    # writes a .zip: report.json, report.md, manifest.sha256; returns the path
def verify_bundle(path: str) -> dict              # {"ok": bool, "mismatches": [str], "files": int}
# nomen_cli.py — standalone entry, does NOT touch fingerprint/cli.py
#   py -3.12 -m fingerprint.nomen_cli resolve <query> --type <t> [--json] [--out bundle.zip]
#   py -3.12 -m fingerprint.nomen_cli watch run|list|add <query>
```
Resolve uses `Searcher` directly, prints a compact table by default and the raw JSON with
`--json`. Exit codes: 0 ok, 1 error, 2 usage.

### Lane G — MCP server (`fingerprint/mcp_server.py`)

```python
# py -3.12 -m fingerprint.mcp_server    (stdio, JSON-RPC 2.0, no dependencies)
# methods: initialize, tools/list, tools/call, notifications/initialized (ignore), ping
# tools: nomen_resolve(query, type), nomen_graph_neighbours(node, depth),
#        nomen_watchlist_add(query, type), nomen_watchlist_run()
```
Handles newline-delimited JSON messages on stdin, one JSON object per response on stdout.
Never print anything else to stdout (logging to stderr only). `nomen_graph_neighbours` should
import `fingerprint.graph` lazily and return `{"error": "graph module unavailable"}` if absent,
since the integrator lands that module.

## Reporting

Your summary must contain: files created, the exact test command, its real output, one live
call result with actual values, and anything you deliberately did not implement (with reason).
Do not claim a feature works without the pasted evidence.
