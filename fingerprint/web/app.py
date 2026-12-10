"""Nomen web dashboard (internal package: fingerprint) — FastAPI + SSE streaming.

Run directly to start the server::

    python -m fingerprint.web.app --host 127.0.0.1 --port 8123
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import socket
import time
from collections.abc import AsyncIterator
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

import uvicorn
from fastapi import Body, FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sse_starlette.sse import EventSourceResponse
from starlette.middleware.base import BaseHTTPMiddleware

__version__ = "0.2.1"

from fingerprint.constants import DATA_DIR, ROOT_DIR, STATIC_DIR, TEMPLATES_DIR

ROOT = ROOT_DIR
from fingerprint import evidence as evidence_mod
from fingerprint import graph as graph_mod
from fingerprint.auth_loader import (
    load_auth_tokens,  # Load .env / vault tokens before search
)
from fingerprint.client import is_private_target, new_client
from fingerprint.models import SearchResult
from fingerprint.registry import TIER1_PLATFORM_IDS, TIER2_PLATFORM_IDS, get_platform
from fingerprint.searcher import Searcher
from fingerprint.web.history import (
    clear_history,
    delete_search,
    get_recent,
    history_counts,
    list_searches,
    log_search,
)
from fingerprint.web.settings import apply_env, load_settings, save_settings

ALLOWED_QUERY_TYPES = {"username", "email", "phone", "name", "people", "address", "map", "domain", "data", "ip", "ipaddress"}

app = FastAPI(
    title="NOMEN — Identity Intelligence",
    description="Search public profiles across platforms",
    version="0.1.0",
)

# CSRF middleware: reject cross-origin state-changing requests. Single-operator
# localhost app — Origin must match the bound host/port; absent Origin is
# allowed so CLI/curl/programmatic clients keep working. Read-only methods
# (GET/HEAD/OPTIONS) are not checked.
_ALLOWED_ORIGIN_HOSTS = {"127.0.0.1", "localhost", "::1", "[::1]"}


def _origin_ok(origin: str) -> bool:
    """Accept any loopback origin, on whatever port the server actually bound.

    Hardcoding 8123 meant every POST from the UI was 403'd as soon as the
    launcher picked another port (8124, 8125 ...). Loopback-only is the security
    property that matters here, not the port number.
    """
    try:
        parts = urlsplit(origin)
    except ValueError:
        return False
    return parts.scheme in {"http", "https"} and (parts.hostname or "") in _ALLOWED_ORIGIN_HOSTS


def _is_state_changing(method: str) -> bool:
    return method.upper() in {"POST", "PUT", "PATCH", "DELETE"}


class _CsrfMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        if not _is_state_changing(request.method):
            return await call_next(request)
        origin = request.headers.get("origin")
        if origin is not None and not _origin_ok(origin):
            return JSONResponse({"error": "forbidden"}, status_code=403)
        return await call_next(request)


app.add_middleware(_CsrfMiddleware)


# Security headers on every response.
@app.middleware("http")
async def _security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline'; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: https:; "
        "connect-src 'self';"
    )
    return response


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
templates = Jinja2Templates(directory=TEMPLATES_DIR)

_LOG = logging.getLogger("nomen")

_opsec_mgr = None


def _opsec():
    """Lazily-created OPSEC manager (file I/O + SQLite, so not at import time)."""
    global _opsec_mgr
    if _opsec_mgr is None:
        from fingerprint.opsec import EgressManager

        _opsec_mgr = EgressManager()
    return _opsec_mgr


# Load auth tokens (.env file or existing env vars) before first search.
# This enables gmail_people and grammarly_license stubs to become live
# when GMAIL_OAUTH_TOKEN / GRAMMARLY_API_KEY are configured.
_auth_tokens = load_auth_tokens()
apply_env(load_settings())

# Route outbound requests through the OPSEC pool when one is configured. With an
# empty pool this is a no-op and behaviour is unchanged.
try:
    from fingerprint.client import set_default_router
    from fingerprint.egress_router import EgressRouter

    set_default_router(EgressRouter())
except Exception:
    pass


def _platform_icon_url(platform_id: str) -> str:
    """Build a Google favicon URL for a platform."""
    p = get_platform(platform_id)
    url = p.url_pattern.replace("{identifier}", "example")
    return f"https://t2.gstatic.com/faviconV2?client=SOCIAL&type=FAVICON&fallback_opts=TYPE,SIZE,URL&url={url}"


def _fmt_count(n: int) -> str:
    if n >= 1000:
        return f"{n / 1000:.1f}K"
    return f"{n:,}"


def _fmt_duration(ms: float) -> str:
    if ms < 1000:
        return f"{ms:.0f}ms"
    return f"{ms / 1000:.1f}s"


def _result_to_dict(r: SearchResult) -> dict:
    d: dict = {
        "platform_id": r.platform_id,
        "platform_name": r.platform_name,
        "exists": r.exists,
        "latency_ms": round(r.latency_ms, 1),
        "profile_url": r.profile_url,
        "error": r.error,
    }
    # every field ships with its own receipt: source, confidence, fetch time, expiry
    try:
        d = evidence_mod.stamp_result(d)
    except Exception:
        pass
    if r.profile:
        d["profile"] = r.profile.to_dict()
    return d


def _format_profile_fields(profile: dict | None) -> list[tuple[str, str]]:
    """Convert profile dict to list of (label, value) for display."""
    if not profile:
        return []
    fields: list[tuple[str, str]] = []
    p = profile

    if p.get("display_name"):
        fields.append(("display_name", p["display_name"]))
    if p.get("username"):
        fields.append(("username", f"@{p['username']}"))
    if p.get("bio"):
        fields.append(("bio", p["bio"]))
    if p.get("description"):
        fields.append(("description", p["description"]))
    if p.get("location"):
        fields.append(("location", p["location"]))
    if p.get("website"):
        fields.append(("website", p["website"]))
    if p.get("followers_count") is not None:
        fields.append(("followers_count", _fmt_count(p["followers_count"])))
    if p.get("following_count") is not None:
        fields.append(("following_count", _fmt_count(p["following_count"])))
    if p.get("posts_count") is not None:
        fields.append(("posts_count", _fmt_count(p["posts_count"])))
    if p.get("public_repos_count") is not None:
        fields.append(("public_repos_count", _fmt_count(p["public_repos_count"])))
    if p.get("created_at"):
        fields.append(("created_at", p["created_at"][:10]))
    if p.get("joined_date"):
        fields.append(("joined_date", p["joined_date"]))
    if p.get("avatar_url"):
        fields.append(("avatar_url", p["avatar_url"]))
    if p.get("banner_url"):
        fields.append(("banner_url", p["banner_url"]))
    if p.get("profile_url"):
        fields.append(("profile_url", p["profile_url"]))
    if p.get("is_private") is not None:
        fields.append(("is_private", "Private" if p["is_private"] else "Public"))

    extra = p.get("extra")
    if isinstance(extra, dict):
        for k, v in extra.items():
            if isinstance(v, (str, int, float, bool)) and v:
                label = k.replace("_", " ").title()
                val = str(v) if not isinstance(v, bool) else ("Yes" if v else "No")
                fields.append((f"extra_{k}", val))

    return fields


async def _run_search_and_stream(
    query: str,
    query_type: str,
    platforms: list[str] | None,
    timeout: float,
    concurrency: int,
    log_enabled: bool = True,
    graph_enabled: bool = True,
) -> AsyncIterator[tuple[str, dict]]:
    """Run a search and yield (event_name, event_data) tuples for SSE."""
    client = new_client(timeout=timeout)
    searcher = Searcher(
        concurrency=concurrency,
        timeout=timeout,
        platforms=platforms,
        client=client,
        query_type=query_type,
    )

    started_wall = time.monotonic()
    async with searcher:
        started_at = datetime.now(timezone.utc).isoformat()
        hits_count = 0
        total_count = 0
        platform_hits: dict[str, int] = {}

        async for result in searcher.search(query):
            total_count += 1
            if graph_enabled:
                try:
                    graph_mod.ingest_result(query, query_type, _result_to_dict(result))
                except Exception:
                    # the graph must never break a search
                    pass
            if result.exists:
                hits_count += 1
                platform_hits[result.platform_id] = platform_hits.get(result.platform_id, 0) + 1

            yield ("result", _result_to_dict(result))

        completed_at = datetime.now(timezone.utc).isoformat()
        # wall clock, not the spread between the first and last platform: a
        # single-checker search (phone, name, domain) always reported 0ms.
        duration_ms = (time.monotonic() - started_wall) * 1000.0

        if log_enabled:
            log_search(
                query=query,
                query_type=query_type,
                started_at=started_at,
                completed_at=completed_at,
                duration_ms=duration_ms,
                hits=hits_count,
                total=total_count,
            )

        summary = {
            "query": query,
            "query_type": query_type,
            "duration_ms": round(duration_ms, 1),
            "hits": hits_count,
            "total": total_count,
            "platform_hits": platform_hits,
            "completed_at": completed_at,
        }
        yield ("done", summary)


@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request) -> HTMLResponse:
    """Render the main dashboard page."""
    # Refresh auth state on every page load (tokens may change via .env or vault)
    auth_state = load_auth_tokens()
    gmail_active = bool(auth_state.get("GMAIL_OAUTH_TOKEN"))
    grammarly_active = bool(auth_state.get("GRAMMARLY_API_KEY"))
    recent = get_recent(20)
    return templates.TemplateResponse(
        request,
        "dashboard.html",
        {
            "request": request,
            "recent_searches": recent,
            "tier1_count": len(TIER1_PLATFORM_IDS),
            "tier2_count": len(TIER2_PLATFORM_IDS),
            "total_count": len(TIER1_PLATFORM_IDS) + len(TIER2_PLATFORM_IDS),
            "favicon_url": "/static/favicon.ico",
            "gmail_auth_active": gmail_active,
            "grammarly_auth_active": grammarly_active,
        },
    )


@app.get("/stream")
async def stream(
    request: Request,
    q: str = Query(..., description="Search query"),
    type: str = Query(default="username", description="Query type"),
    platforms: str = Query(default=None, description="Comma-separated platform IDs"),
    timeout: float | None = Query(default=None, description="Per-check timeout"),
    concurrency: int | None = Query(default=None, description="Parallel slots"),
) -> EventSourceResponse:
    """SSE endpoint — streams search results as they arrive."""
    platform_list: list[str] | None = None
    if platforms:
        platform_list = [p.strip() for p in platforms.split(",") if p.strip()]

    # A bad request must be a 400, not a 15-second sweep of 41 platforms against
    # an empty string or a nonsense type (that used to fall through to username).
    q = (q or "").strip()
    if not q:
        raise HTTPException(status_code=400, detail="Query is empty.")
    if len(q) > 200:
        raise HTTPException(status_code=400, detail="Query is longer than 200 characters.")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in q):
        raise HTTPException(status_code=400, detail="Query contains control characters.")
    type = (type or "username").strip().lower()
    if type not in ALLOWED_QUERY_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown query type '{type}'. Use one of: {', '.join(sorted(ALLOWED_QUERY_TYPES))}.",
        )

    # OPSEC cooldown — refuse to search a burned target
    try:
        if _opsec().is_burned("operator", q):
            raise HTTPException(status_code=429, detail="target is under cooldown")
    except HTTPException:
        raise
    except Exception:
        # OPSEC check failure must not block searches
        pass

    saved = load_settings()
    timeout = timeout or float(saved["timeout"])
    concurrency = concurrency or int(saved["concurrency"])

    async def event_generator() -> AsyncIterator[dict]:
        async for event_name, event_data in _run_search_and_stream(
            query=q,
            query_type=type,
            platforms=platform_list,
            timeout=timeout,
            concurrency=concurrency,
            log_enabled=bool(saved.get("history_enabled", True)),
            graph_enabled=bool(saved.get("graph_enabled", True)),
        ):
            yield {"event": event_name, "data": json.dumps(event_data)}

    return EventSourceResponse(event_generator())


def _pick_port(start: int = 8123) -> int:
    for port in range(start, start + 50):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.3)
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    return start


# ---------------------------------------------------------------------------
# JSON API — settings and history (self-hosted: no accounts, no plans)
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Entity graph — every hit becomes a node, every relation an edge
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Extended sources — keyless modules from the capability expansion
# Every handler imports lazily so a missing/broken module degrades to a JSON
# error instead of taking the whole app down.
# ---------------------------------------------------------------------------

def _err(exc: Exception) -> JSONResponse:
    """Log the real exception server-side; return a sanitized response to the client.

    ValueError (bad input) -> HTTP 400. Anything else -> HTTP 500. The body never
    leaks type(exc).__name__ or the raw exception text.
    """
    status_code = 400 if isinstance(exc, ValueError) else 500
    _LOG.exception("request failed: %s: %s", type(exc).__name__, exc)
    return JSONResponse(
        {"error": "bad request" if status_code == 400 else "internal error"},
        status_code=status_code,
    )


@app.get("/api/sources/pgp")
async def api_pgp(q: str = Query(...), by: str = Query(default="domain")) -> JSONResponse:
    try:
        from fingerprint.sources import pgp
        data = await (pgp.by_name(q) if by == "name" else pgp.by_domain(q))
        return JSONResponse(data)
    except Exception as exc:
        return _err(exc)


@app.get("/api/sources/github")
async def api_github(name: str = Query(default=""), org: str = Query(default="")) -> JSONResponse:
    try:
        from fingerprint.sources import github_people
        if org:
            return JSONResponse(await github_people.org_members(org))
        if name:
            return JSONResponse(await github_people.search_name(name))
        raise ValueError("give name or org")
    except Exception as exc:
        return _err(exc)


@app.get("/api/sources/orgchart")
async def api_orgchart(domain: str = Query(...), org: str = Query(default="")) -> JSONResponse:
    try:
        if is_private_target(domain):
            return JSONResponse({"error": "private or reserved address not allowed"}, status_code=400)
        from fingerprint.sources import orgchart
        return JSONResponse(await orgchart.build(domain, github_org=org or None))
    except Exception as exc:
        return _err(exc)


@app.get("/api/sources/crtsh")
async def api_crtsh(domain: str = Query(...), limit: int = Query(default=300, ge=1, le=1000)) -> JSONResponse:
    try:
        if is_private_target(domain):
            return JSONResponse({"error": "private or reserved address not allowed"}, status_code=400)
        from fingerprint.sources import crtsh
        return JSONResponse(await crtsh.subdomains(domain, limit=limit))
    except Exception as exc:
        return _err(exc)


@app.get("/api/sources/favicon")
async def api_favicon(target: str = Query(...)) -> JSONResponse:
    try:
        if is_private_target(target):
            return JSONResponse({"error": "private or reserved address not allowed"}, status_code=400)
        from fingerprint.sources import favicon
        return JSONResponse(await favicon.fingerprint(target))
    except Exception as exc:
        return _err(exc)


@app.get("/api/sources/tls")
async def api_tls(host: str = Query(...)) -> JSONResponse:
    try:
        if is_private_target(host):
            return JSONResponse({"error": "private or reserved address not allowed"}, status_code=400)
        from fingerprint.sources import tls_cluster
        return JSONResponse(await tls_cluster.cert_fingerprint(host))
    except Exception as exc:
        return _err(exc)


@app.get("/api/sources/netblock")
async def api_netblock(ip: str = Query(...), limit: int = Query(default=32, ge=1, le=254)) -> JSONResponse:
    try:
        import ipaddress
        import socket

        from fingerprint.sources import netblock
        target = ip.strip()
        if is_private_target(target):
            return JSONResponse({"error": "private or reserved address not allowed"}, status_code=400)
        try:
            ipaddress.ip_address(target)
        except ValueError:
            # The Data pane feeds this same field as the other tools, which may
            # hold a hostname; resolve it rather than returning a ValueError card.
            resolved = await asyncio.to_thread(lambda: socket.gethostbyname(ip.strip()))
            if is_private_target(resolved):
                return JSONResponse({"error": "resolved address is private or reserved"}, status_code=400)
            target = resolved
        return JSONResponse(await netblock.neighbours(target, limit=limit))
    except Exception as exc:
        return _err(exc)


@app.get("/api/sources/mail")
async def api_mail(domain: str = Query(...)) -> JSONResponse:
    try:
        if is_private_target(domain):
            return JSONResponse({"error": "private or reserved address not allowed"}, status_code=400)
        from fingerprint.sources import mail_dns
        return JSONResponse(await mail_dns.mail_chain(domain))
    except Exception as exc:
        return _err(exc)


@app.get("/api/sources/patterns")
async def api_patterns(first: str = Query(...), last: str = Query(...), domain: str = Query(...)) -> JSONResponse:
    try:
        if is_private_target(domain):
            return JSONResponse({"error": "private or reserved address not allowed"}, status_code=400)
        from fingerprint.sources import email_patterns
        return JSONResponse(await email_patterns.propose(first, last, domain))
    except Exception as exc:
        return _err(exc)


@app.get("/api/sources/trust")
async def api_trust(platform: str = Query(...), username: str = Query(...)) -> JSONResponse:
    try:
        import fingerprint.checkers  # noqa: F401  (registers every checker)
        from fingerprint import scoring
        from fingerprint.registry import get_checker_class
        checker = get_checker_class(platform)()
        result = await checker.check(username)
        profile = result.profile.to_dict() if result.profile else {}
        profile.setdefault("exists", result.exists)
        # The HTML-scraped GitHub profile has no created_at or follower count, which
        # made every account look brand new. Pull the API record when we can.
        if platform == "github":
            try:
                import httpx
                async with httpx.AsyncClient(timeout=8, headers={"User-Agent": "Nomen/0.1", "Accept": "application/json"}) as c:
                    r = await c.get(f"https://api.github.com/users/{username}")
                    if r.status_code == 200:
                        api = r.json()
                        for src_key, dst_key in (
                            ("created_at", "created_at"), ("followers", "followers"),
                            ("following", "following_count"), ("public_repos", "public_repos_count"),
                            ("bio", "bio"), ("blog", "website"), ("company", "company"),
                            ("location", "location"), ("email", "email"), ("name", "display_name"),
                            ("avatar_url", "avatar_url"),
                        ):
                            if api.get(src_key):
                                profile.setdefault(dst_key, api[src_key])
            except Exception:
                pass
        if not result.exists:
            return JSONResponse({"platform": platform, "username": username, "exists": False, "score": None,
                                 "note": "No account on that platform, so there is nothing to score.",
                                 "profile_url": None})
        score = scoring.trust_score(profile)
        return JSONResponse({"platform": platform, "username": username, "exists": True, "score": score,
                             "profile_url": result.profile_url})
    except Exception as exc:
        return _err(exc)


# ---- OPSEC egress -----------------------------------------------------------

@app.get("/api/opsec/status")
async def api_opsec_status() -> JSONResponse:
    try:
        from fingerprint.opsec import EgressManager
        m = EgressManager()
        return JSONResponse({"status": m.status(), "burns": m.burns(limit=50)})
    except Exception as exc:
        return _err(exc)


@app.get("/api/opsec/leak")
async def api_opsec_leak(source: str = Query(default="direct")) -> JSONResponse:
    try:
        from fingerprint.opsec import leak_warning
        return JSONResponse(leak_warning(source))
    except Exception as exc:
        return _err(exc)


@app.post("/api/opsec/burn")
async def api_opsec_burn(payload: dict = Body(default_factory=dict)) -> JSONResponse:
    try:
        from fingerprint.opsec import EgressManager
        identity = str(payload.get("identity") or "").strip()
        target = str(payload.get("target") or "").strip()
        if not identity or not target:
            raise ValueError("identity and target are required")
        return JSONResponse(EgressManager().record_burn(
            identity, target, str(payload.get("reason") or "manual"), int(payload.get("ttl_hours") or 24)))
    except Exception as exc:
        return _err(exc)


@app.delete("/api/opsec/burn/{burn_id}")
async def api_opsec_clear(burn_id: int) -> JSONResponse:
    try:
        from fingerprint.opsec import EgressManager
        return JSONResponse({"cleared": EgressManager().clear_burn(burn_id)})
    except Exception as exc:
        return _err(exc)


# ---- Watchlist --------------------------------------------------------------

@app.get("/api/watchlist")
async def api_watchlist() -> JSONResponse:
    try:
        from fingerprint import watchlist
        return JSONResponse({"targets": watchlist.targets()})
    except Exception as exc:
        return _err(exc)


@app.post("/api/watchlist")
async def api_watchlist_add(payload: dict = Body(default_factory=dict)) -> JSONResponse:
    try:
        from fingerprint import watchlist
        query = str(payload.get("query") or "").strip()
        if not query:
            raise ValueError("query is required")
        return JSONResponse(watchlist.add(query, str(payload.get("query_type") or "username")))
    except Exception as exc:
        return _err(exc)


@app.delete("/api/watchlist/{target_id}")
async def api_watchlist_remove(target_id: int) -> JSONResponse:
    try:
        from fingerprint import watchlist
        return JSONResponse({"removed": watchlist.remove(target_id)})
    except Exception as exc:
        return _err(exc)


@app.post("/api/watchlist/{target_id}/run")
async def api_watchlist_run_one(target_id: int) -> JSONResponse:
    try:
        from fingerprint import watchlist
        return JSONResponse(await watchlist.run_target(target_id))
    except Exception as exc:
        return _err(exc)


@app.post("/api/watchlist/run")
async def api_watchlist_run_all() -> JSONResponse:
    try:
        from fingerprint import watchlist
        return JSONResponse(await watchlist.run_all())
    except Exception as exc:
        return _err(exc)


@app.get("/api/watchlist/{target_id}/history")
async def api_watchlist_history(target_id: int, limit: int = Query(default=20, ge=1, le=100)) -> JSONResponse:
    try:
        from fingerprint import watchlist
        return JSONResponse({"rows": watchlist.history(target_id, limit=limit)})
    except Exception as exc:
        return _err(exc)

# ---------------------------------------------------------------------------
# Round 2 surfaces: origin hunt, batch lane, alerts, provenance
# ---------------------------------------------------------------------------

@app.get("/api/health")
async def api_health() -> JSONResponse:
    """Liveness probe used by the launcher and by monitors.

    ``app`` identifies the service: the launcher refuses to treat a foreign
    listener on a NOMEN port (SpiderFoot, dev servers) as its own instance.
    """
    return JSONResponse({"status": "ok", "app": "nomen", "version": __version__})


@app.get("/api/origin")
async def api_origin(
    domain: str = Query(...),
    hosts: int = Query(default=12, ge=1, le=40),
    budget: float = Query(default=35.0, ge=5.0, le=120.0),
) -> JSONResponse:
    try:
        if is_private_target(domain):
            return JSONResponse({"error": "private or reserved address not allowed"}, status_code=400)
        from fingerprint.origin import hunt
        return JSONResponse(await hunt(domain, max_hosts=hosts, budget_s=budget))
    except Exception as exc:
        return _err(exc)


@app.post("/api/batch")
async def api_batch_submit(payload: dict = Body(default_factory=dict)) -> JSONResponse:
    try:
        from fingerprint import batch
        raw = payload.get("items")
        if isinstance(raw, str):
            items = raw.splitlines()
        elif isinstance(raw, list):
            items = [str(x) for x in raw]
        else:
            items = []
        items = [i.strip() for i in items if str(i).strip()]
        if not items:
            raise ValueError("no items supplied")
        job = batch.submit(
            items,
            query_type=str(payload.get("query_type") or "username"),
            pacing_s=float(payload.get("pacing_s") or 2.0),
        )
        return JSONResponse(job)
    except Exception as exc:
        return _err(exc)


@app.get("/api/batch")
async def api_batch_jobs(limit: int = Query(default=20, ge=1, le=100)) -> JSONResponse:
    try:
        from fingerprint import batch
        return JSONResponse({"jobs": batch.jobs(limit=limit)})
    except Exception as exc:
        return _err(exc)


@app.get("/api/batch/{job_id}")
async def api_batch_status(job_id: str) -> JSONResponse:
    try:
        from fingerprint import batch
        st = batch.status(job_id)
        if st is None:
            return JSONResponse({"error": f"unknown job_id: {job_id}"}, status_code=404)
        return JSONResponse(st)
    except Exception as exc:
        return _err(exc)


@app.get("/api/batch/{job_id}/results")
async def api_batch_results(job_id: str) -> JSONResponse:
    try:
        from fingerprint import batch
        return JSONResponse({"results": batch.results(job_id)})
    except Exception as exc:
        return _err(exc)


@app.post("/api/batch/{job_id}/cancel")
async def api_batch_cancel(job_id: str) -> JSONResponse:
    try:
        from fingerprint import batch
        return JSONResponse({"cancelled": batch.cancel(job_id)})
    except Exception as exc:
        return _err(exc)


@app.get("/api/batch/{job_id}/export")
async def api_batch_export(job_id: str) -> Response:
    from fastapi.responses import PlainTextResponse

    from fingerprint import batch
    path = str(DATA_DIR / f"batch-{job_id}.csv")
    try:
        batch.export_csv(job_id, path)
        body = Path(path).read_text(encoding="utf-8")
    except ValueError:
        return JSONResponse({"error": f"unknown job_id: {job_id}"}, status_code=404)
    except Exception as exc:
        return JSONResponse({"error": f"{type(exc).__name__}: {exc}"}, status_code=200)
    return PlainTextResponse(body, media_type="text/csv", headers={
        "Content-Disposition": f'attachment; filename="nomen-batch-{job_id}.csv"'
    })


@app.get("/api/opsec/proxies")
async def api_opsec_proxies() -> JSONResponse:
    try:
        from fingerprint import client as client_mod
        from fingerprint.opsec import EgressManager

        router = getattr(client_mod, "_DEFAULT_ROUTER", None)
        proxies = router.proxies() if router else EgressManager().proxies()
        return JSONResponse({"proxies": proxies})
    except Exception as exc:
        return _err(exc)


@app.post("/api/opsec/proxies")
async def api_opsec_proxy_add(payload: dict = Body(default_factory=dict)) -> JSONResponse:
    try:
        url = str(payload.get("url") or "").strip()
        if not url:
            raise ValueError("proxy url required")
        tags = payload.get("source_tags") or []
        if isinstance(tags, str):
            tags = [t.strip() for t in tags.split(",")]
        from fingerprint.opsec import EgressManager

        mgr = EgressManager()
        added = mgr.add_proxy(url, tags, str(payload.get("label") or ""))
        _refresh_router()
        return JSONResponse({"proxy": added, "proxies": mgr.proxies()})
    except Exception as exc:
        return _err(exc)


@app.delete("/api/opsec/proxies")
async def api_opsec_proxy_delete(url: str = Query(...)) -> JSONResponse:
    try:
        from fingerprint.opsec import EgressManager

        mgr = EgressManager()
        removed = mgr.remove_proxy(url)
        _refresh_router()
        return JSONResponse({"removed": removed, "proxies": mgr.proxies()})
    except Exception as exc:
        return _err(exc)


def _refresh_router() -> None:
    """Push a pool change into the router the client already holds."""
    try:
        from fingerprint import client as client_mod
        router = getattr(client_mod, "_DEFAULT_ROUTER", None)
        if router is not None and hasattr(router, "reload"):
            router.reload()
    except Exception:
        pass

@app.post("/api/batch/{job_id}/retry")
async def api_batch_retry(job_id: str) -> JSONResponse:
    try:
        from fingerprint import batch
        return JSONResponse(batch.retry(job_id))
    except Exception as exc:
        return _err(exc)


@app.get("/api/scheduler")
async def api_scheduler() -> JSONResponse:
    try:
        from fingerprint import scheduler
        return JSONResponse(scheduler.state())
    except Exception as exc:
        return _err(exc)


@app.get("/api/bundle")
async def api_bundle(
    q: str = Query(...),
    type: str = Query(default="username"),
) -> Response:
    """Re-run a query server-side and return the reproducible evidence zip."""
    from fastapi.responses import FileResponse

    from fingerprint import evidence as evidence_mod
    from fingerprint.report import build_bundle
    from fingerprint.searcher import Searcher

    if type not in ALLOWED_QUERY_TYPES:
        return JSONResponse({"error": f"unknown query type {type!r}"}, status_code=422)
    out = DATA_DIR / f"bundle-{int(time.time())}.zip"
    try:
        async with Searcher(query_type=type) as searcher:
            job = await searcher.search_blocking(q)
        entities = evidence_mod.attach_to_bundle(
            [
                {
                    "platform_id": r.platform_id,
                    "platform": r.platform_name,
                    "exists": r.exists,
                    "latency_ms": round(r.latency_ms, 1),
                    "profile_url": r.profile_url,
                    "error": r.error,
                    "profile": r.profile.to_dict() if r.profile else None,
                }
                for r in job.results
            ]
        )
        path = build_bundle(str(out), title=f"Nomen — {q}", entities=entities, notes=f"type={type}")
        return FileResponse(path, media_type="application/zip", filename="nomen-evidence.zip")
    except Exception as exc:
        return _err(exc)

@app.get("/api/alerts")
async def api_alerts_get() -> JSONResponse:
    try:
        from fingerprint import alerts
        return JSONResponse(alerts.config())
    except Exception as exc:
        return _err(exc)


@app.put("/api/alerts")
async def api_alerts_put(payload: dict = Body(default_factory=dict)) -> JSONResponse:
    try:
        from fingerprint import alerts, scheduler

        cfg = alerts.save_config(payload)
        scheduler.start(float(cfg.get("interval_hours") or 0))
        return JSONResponse(cfg)
    except Exception as exc:
        return _err(exc)


@app.post("/api/alerts/test")
async def api_alerts_test(payload: dict = Body(default_factory=dict)) -> JSONResponse:
    """Dry-run a message so the operator can see the shape without sending."""
    try:
        from fingerprint import alerts
        run = {
            "target_id": 0,
            "query": str(payload.get("query") or "test-target"),
            "run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "hits": 1,
            "total": 1,
            "first_run": False,
            "changes": {"added": ["github"], "removed": [], "changed": ["twitter"]},
        }
        return JSONResponse({"message": alerts.build_message(run),
                             "config": alerts.config()})
    except Exception as exc:
        return _err(exc)

@app.get("/api/graph/stats")
async def api_graph_stats() -> JSONResponse:
    return JSONResponse(graph_mod.stats())


@app.get("/api/graph/recent")
async def api_graph_recent(limit: int = Query(default=40, ge=1, le=200)) -> JSONResponse:
    return JSONResponse({"nodes": graph_mod.recent(limit=limit)})


@app.get("/api/graph/node/{node_id:path}")
async def api_graph_node(node_id: str, depth: int = Query(default=1, ge=1, le=3)) -> JSONResponse:
    data = graph_mod.neighbours(node_id, depth=depth)
    if not data["nodes"]:
        raise HTTPException(status_code=404, detail="No such node in the graph")
    data["suggestions"] = graph_mod.suggestions(node_id)
    return JSONResponse(data)


@app.get("/api/graph/export")
async def api_graph_export(node_id: str | None = Query(default=None), depth: int = Query(default=2, ge=1, le=3)) -> JSONResponse:
    return JSONResponse(graph_mod.export(node_id, depth=depth))


@app.delete("/api/graph")
async def api_graph_clear() -> JSONResponse:
    return JSONResponse(graph_mod.clear())

@app.get("/api/settings")
async def api_get_settings() -> JSONResponse:
    return JSONResponse(load_settings())


@app.put("/api/settings")
async def api_put_settings(payload: dict = Body(default_factory=dict)) -> JSONResponse:
    return JSONResponse(save_settings(payload))


@app.get("/api/history")
async def api_history(
    type: str = Query(default="all"),
    q: str = Query(default=""),
    limit: int = Query(default=200, ge=1, le=500),
) -> JSONResponse:
    return JSONResponse({
        "counts": history_counts(),
        "rows": list_searches(query_type=type, q=q.strip() or None, limit=limit),
    })


@app.delete("/api/history/{search_id}")
async def api_history_delete(search_id: int) -> JSONResponse:
    removed = delete_search(search_id)
    if not removed:
        raise HTTPException(status_code=404, detail="No such history row")
    return JSONResponse({"deleted": removed})


@app.delete("/api/history")
async def api_history_clear() -> JSONResponse:
    return JSONResponse({"deleted": clear_history()})



@app.on_event("startup")
async def _startup() -> None:
    """Start the watch scheduler if the alerts config asks for one."""
    try:
        from fingerprint import scheduler
        from fingerprint.alerts import config as alerts_config

        scheduler.start(float(alerts_config().get("interval_hours") or 0))
    except Exception:
        pass


@app.on_event("shutdown")
async def _shutdown_browser() -> None:
    """Release the shared Chromium and stop the scheduler on exit."""
    try:
        from fingerprint import scheduler

        scheduler.stop()
    except Exception:
        pass
    try:
        from fingerprint.checkers.tier2 import shutdown_browser
        await shutdown_browser()
    except Exception:
        pass


def run_server(host: str = "127.0.0.1", port: int = 8123, debug: bool = False) -> None:
    """Run the FastAPI dashboard with Uvicorn."""
    print(f"starting fingerprint dashboard on http://{host}:{port}")
    uvicorn.run(app, host=host, port=port, log_level="info" if not debug else "debug")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="fingerprint-web",
        description="Nomen web dashboard — self-hosted identity intelligence UI",
    )
    parser.add_argument(
        "--host",
        default=os.environ.get("FINGERPRINT_HOST", "127.0.0.1"),
        help="Bind host (default: 127.0.0.1)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("FINGERPRINT_PORT", "0")),
        help="Bind port (default: first free port starting at 8123)",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Run with uvicorn debug logging",
    )
    args = parser.parse_args(argv)

    port = args.port if args.port else _pick_port(8123)
    run_server(host=args.host, port=port, debug=args.debug)


if __name__ == "__main__":
    main()
