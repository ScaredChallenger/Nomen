"""Assert-based checks for Lane B egress routing.

Run: PYTHONPATH= py -3.12 tests/test_egress.py
"""
from __future__ import annotations

import asyncio
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import httpx  # noqa: E402

from fingerprint.client import FingerprintClient, new_client, set_default_router  # noqa: E402
from fingerprint.egress_router import EgressRouter, source_tag_for  # noqa: E402
from fingerprint.opsec import EgressManager  # noqa: E402

failures = []


def check(label, cond, detail=""):
    if cond:
        print(f"ok   {label}")
    else:
        print(f"FAIL {label} {detail}")
        failures.append(label)


def make_router(proxies):
    tmp = Path(tempfile.mkdtemp(prefix="egress_test_"))
    cfg = tmp / "egress.json"
    db = tmp / "opsec.db"
    cfg.write_text(json.dumps({"proxies": proxies}), encoding="utf-8")
    return EgressRouter(config_path=str(cfg), db_path=str(db)), tmp


# --- source_tag_for ------------------------------------------------------

check("github tag", source_tag_for("https://github.com/octocat") == "github")
check("api.github tag", source_tag_for("https://api.github.com/x") == "github")
check("reddit tag", source_tag_for("https://www.reddit.com/r/x") == "reddit")
check("hostname fallback", source_tag_for("https://example.com/path") == "example.com")

# --- empty pool ----------------------------------------------------------
router, tmp = make_router([])
check("empty pool proxy_for is None", router.proxy_for("https://github.com/x") is None)
check(
    "empty pool manager status",
    router.manager.status() == {"proxies": 0, "burns": 0, "active": {"burns": 0}},
)
shutil.rmtree(tmp, ignore_errors=True)

# --- pick by source tag --------------------------------------------------
PROXIES = [
    {"url": "socks5://proxy1.example:1080", "label": "resi-1", "source_tags": ["github"]},
    {"url": "http://proxy2.example:8080", "label": "dc-2", "source_tags": ["reddit"]},
]
router, tmp = make_router(PROXIES)
check(
    "proxy_for github",
    router.proxy_for("https://github.com/x") == "socks5://proxy1.example:1080",
)
check(
    "proxy_for reddit",
    router.proxy_for("https://www.reddit.com/r/x") == "http://proxy2.example:8080",
)
check("proxy_for untagged source", router.proxy_for("https://example.com/x") is None)
check(
    "proxy_for tag case-insensitive",
    router.proxy_for("https://GITHUB.COM/x") == "socks5://proxy1.example:1080",
)
shutil.rmtree(tmp, ignore_errors=True)

# --- burn semantics ------------------------------------------------------
router, tmp = make_router([])
burn = router.note_response("https://github.com/x", 403)
check("one 403 returns None", burn is None, str(burn))
check("last not burned after one", router.last()["burned"] is False)
check("last identity direct", router.last()["identity"] == "direct")
check("last source tag", router.last()["source"] == "github")
burn = router.note_response("https://github.com/x", 403)  # same host again -> burn
check(
    "two 403s same host+identity returns burn",
    isinstance(burn, dict) and isinstance(burn.get("id"), int),
    str(burn),
)
check("last burned after two", router.last()["burned"] is True)
shutil.rmtree(tmp, ignore_errors=True)

router, tmp = make_router([])
router.note_response("https://example.com/a", 429)
burn = router.note_response("https://other.example/b", 403)
check("429 and 403 count together only per host", burn is None, str(burn))
burn = router.note_response("https://example.com/c", 429)
check("429+429 burns", isinstance(burn, dict))
shutil.rmtree(tmp, ignore_errors=True)

router, tmp = make_router(PROXIES)
router.note_response("https://github.com/p", 403)  # routed via proxy url
burn = router.note_response("https://github.com/p", 403)
check("proxy identity burns", isinstance(burn, dict), str(burn))
shutil.rmtree(tmp, ignore_errors=True)

# --- last() shape --------------------------------------------------------
router, tmp = make_router([])
router.note_response("https://github.com/x", 200)
last = router.last()
check("last shape", set(last) == {"identity", "source", "status", "burned"}, str(last))
check("last status 200", last["status"] == 200)
shutil.rmtree(tmp, ignore_errors=True)


async def handler_200(request):
    return httpx.Response(200, request=request, json={"ok": True})


async def handler_403(request):
    return httpx.Response(403, request=request)


def patched_client(router, handler):
    client = FingerprintClient(timeout=3, egress=router)

    async def fake_get_client(proxy=None):
        return httpx.AsyncClient(transport=httpx.MockTransport(handler))

    client._get_client = fake_get_client
    return client


# --- client: no router, unchanged behaviour ------------------------------
async def test_no_router():
    client = patched_client(None, handler_200)
    async with client:
        check("no router last_egress None before request", client.last_egress is None)
        resp = await client.get_raw("http://example.com/x")
        check("no router status 200", resp.status_code == 200, resp.status_code)
        check(
            "no router last_egress stays None",
            client.last_egress is None,
        )
    await client.close()


# --- client: note_response wired via last_egress -------------------------
async def test_router_wiring():
    router, tmp = make_router([])
    client = patched_client(router, handler_403)
    async with client:
        check("client last_egress None before request", client.last_egress is None)
        resp1 = await client.get_raw("http://example.com/x")
        check("first 403 status", resp1.status_code == 403)
        le = client.last_egress
        check(
            "last_egress after one 403",
            le is not None and le["burned"] is False and le["identity"] == "direct",
            str(le),
        )
        resp2 = await client.get_raw("http://example.com/x")
        check("second 403 status", resp2.status_code == 403)
        le = client.last_egress
        check(
            "last_egress burned after two 403s",
            le is not None and le["burned"] is True and le["identity"] == "direct",
            str(le),
        )
    await client.close()
    shutil.rmtree(tmp, ignore_errors=True)


# --- client: proxy actually handed to httpx ------------------------------
async def test_proxy_routed():
    router, tmp = make_router(PROXIES)
    client = FingerprintClient(timeout=3, egress=router)

    captured = {}

    async def fake_get_client(proxy=None):
        captured["proxy"] = proxy
        return httpx.AsyncClient(transport=httpx.MockTransport(handler_200))

    client._get_client = fake_get_client
    await client.get_raw("https://github.com/x")
    check(
        "per-request proxy passed to httpx client",
        captured["proxy"] == "socks5://proxy1.example:1080",
        str(captured.get("proxy")),
    )
    await client.close()
    shutil.rmtree(tmp, ignore_errors=True)


# --- set_default_router / new_client -------------------------------------
def test_burn_query():
    tmp = tempfile.mkdtemp()
    mgr = EgressManager(db_path=Path(tmp) / "opsec.db", config_path=Path(tmp) / "egress.json")
    r = EgressRouter(config_path=Path(tmp) / "egress.json", db_path=Path(tmp) / "opsec.db")
    check("no burn before recording", r.is_burned_for_host("github.com") is False, None)
    mgr.record_burn("direct", "github", "http_403", ttl_hours=24)
    check("burn query returns true after recording", r.is_burned_for_host("github.com") is True, None)
    check("other host unaffected", r.is_burned_for_host("reddit.com") is False, None)
    shutil.rmtree(tmp, ignore_errors=True)


def test_default_router():
    router_a, tmp_a = make_router([])
    router_b, tmp_b = make_router([])
    try:
        set_default_router(router_a)
        check(
            "new_client picks up default router",
            new_client()._egress is router_a,
        )
        check(
            "explicit egress overrides default",
            new_client(egress=router_b)._egress is router_b,
        )
        set_default_router(None)
        check("new_client has no router after reset", new_client()._egress is None)
    finally:
        set_default_router(None)
        shutil.rmtree(tmp_a, ignore_errors=True)
        shutil.rmtree(tmp_b, ignore_errors=True)


async def _main():
    await test_no_router()
    await test_router_wiring()
    await test_proxy_routed()
    test_default_router()
    test_burn_query()


if __name__ == "__main__":
    asyncio.run(_main())
    print()
    print("FAILED:", failures if failures else "none")
    sys.exit(1 if failures else 0)
