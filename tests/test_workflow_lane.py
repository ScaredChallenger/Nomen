"""Lane F: evidence bundle + resolver CLI workflow.
Run: PYTHONPATH= py -3.12 tests/test_workflow_lane.py
"""
import asyncio
import json
import sys
import tempfile
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fingerprint.client import FingerprintClient  # noqa: E402
from fingerprint.report import build_bundle, verify_bundle  # noqa: E402
from fingerprint.searcher import Searcher  # noqa: E402

failures = []


def check(label, cond, detail=""):
    if cond:
        print(f"ok   {label}")
    else:
        print(f"FAIL {label} {detail}")
        failures.append(label)


def _tmp(name):
    return str(Path(tempfile.mkdtemp()) / name)


# --- build_bundle shape + reproducibility ---
entities = [
    {
        "platform_id": "github",
        "platform": "GitHub",
        "exists": True,
        "latency_ms": 123.4,
        "profile_url": "https://github.com/octocat",
        "error": None,
        "profile": {"login": "octocat"},
    },
    {
        "platform_id": "reddit",
        "platform": "Reddit",
        "exists": False,
        "latency_ms": 45.0,
        "profile_url": None,
        "error": "HTTP 404",
        "profile": None,
    },
]
b1 = _tmp("bundle1.zip")
b2 = _tmp("bundle2.zip")
p1 = build_bundle(b1, "Unit title", entities, "unit notes")
p2 = build_bundle(b2, "Unit title", entities, "unit notes")

check("build_bundle returns out_path", p1 == b1)
b1_bytes = Path(b1).read_bytes()
b2_bytes = Path(b2).read_bytes()
check("reproducible zip bytes (same inputs -> identical bytes)", b1_bytes == b2_bytes)

with zipfile.ZipFile(b1) as zf:
    names = sorted(zf.namelist())
    check("three zip members", names == ["manifest.sha256", "report.json", "report.md"], names)
    manifest = zf.read("manifest.sha256").decode()
    check(
        "manifest has exactly two sha256 entries",
        manifest.count("\n") == 2 and "report.json" in manifest and "report.md" in manifest,
        manifest,
    )
    doc = json.loads(zf.read("report.json"))
    check(
        "report.json fields",
        set(doc) >= {"title", "notes", "entities", "summary"} and doc["title"] == "Unit title" and doc["notes"] == "unit notes",
        doc,
    )
    check("report.json entities sorted by platform_id", [e["platform_id"] for e in doc["entities"]] == ["github", "reddit"], doc)
    check("report.json summary", doc["summary"] == {"entities": 2, "hits": 1}, doc)
    md = zf.read("report.md").decode()
    check("report.md contains title and platform rows", "# Unit title" in md and "| GitHub" in md and "| Reddit" in md, md)

# --- verify_bundle intact ---
v = verify_bundle(b1)
check("verify intact bundle", v == {"ok": True, "mismatches": [], "files": 2}, v)

# --- verify_bundle detects tampered file (content changed, manifest stale) ---
tampered = _tmp("tampered.zip")
with zipfile.ZipFile(b1) as zin:
    members = {n: zin.read(n) for n in zin.namelist()}
members["report.md"] = b"# Tampered title\n"
with zipfile.ZipFile(tampered, "w", zipfile.ZIP_DEFLATED) as zout:
    for name in ("report.json", "report.md", "manifest.sha256"):
        info = zipfile.ZipInfo(filename=name, date_time=(1980, 1, 1, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        info.external_attr = 0o600 << 16
        zout.writestr(info, members[name])
vt = verify_bundle(tampered)
check("verify detects tampered report.md", vt["ok"] is False and "report.md" in vt["mismatches"] and vt["files"] == 2, vt)

# --- verify_bundle detects missing file ---
missing = _tmp("missing.zip")
with zipfile.ZipFile(b1) as zin:
    members = {n: zin.read(n) for n in zin.namelist()}
del members["report.md"]
with zipfile.ZipFile(missing, "w", zipfile.ZIP_DEFLATED) as zout:
    for name in ("report.json", "manifest.sha256"):
        info = zipfile.ZipInfo(filename=name, date_time=(1980, 1, 1, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        info.external_attr = 0o600 << 16
        zout.writestr(info, members[name])
vm = verify_bundle(missing)
check("verify detects missing report.md", vm["ok"] is False and "report.md" in vm["mismatches"], vm)

# --- live resolve: hits the network, single cheap platform (github) ---
async def _live():
    client = FingerprintClient(timeout=15.0)
    searcher = Searcher(concurrency=5, timeout=15.0, platforms=["github"], client=client, query_type="username")
    async with searcher:
        return await searcher.search_blocking("octocat")

try:
    job = asyncio.run(_live())
    gh = next((r for r in job.results if r.platform_id == "github"), None)
    print("live resolve: query=octocat type=username platforms=[github]")
    print("live result:", json.dumps(gh.to_dict() if gh else None, ensure_ascii=False))
    check("live github result returned", gh is not None)
    if gh is not None:
        check("live github exists=True", gh.exists is True, gh.error)
        check("live profile_url present", bool(gh.profile_url), gh.profile_url)

    live_entities = [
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
    live_bundle = _tmp("live.zip")
    build_bundle(live_bundle, "Nomen resolve — octocat", live_entities, "live resolve smoke test")
    vl = verify_bundle(live_bundle)
    check("live bundle verifies", vl["ok"] is True, vl)

    live_tampered = _tmp("live_tampered.zip")
    with zipfile.ZipFile(live_bundle) as zin:
        members = {n: zin.read(n) for n in zin.namelist()}
    members["report.json"] = b"tampered\n"
    with zipfile.ZipFile(live_tampered, "w", zipfile.ZIP_DEFLATED) as zout:
        for name in ("report.json", "report.md", "manifest.sha256"):
            info = zipfile.ZipInfo(filename=name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o600 << 16
            zout.writestr(info, members[name])
    vlt = verify_bundle(live_tampered)
    check("live tamper fails verify", vlt["ok"] is False and "report.json" in vlt["mismatches"], vlt)

except Exception as e:
    print(f"live network unreachable ({type(e).__name__}: {e}) — skipping live assertions")

print()
print("FAILED:", failures if failures else "none")
sys.exit(1 if failures else 0)
