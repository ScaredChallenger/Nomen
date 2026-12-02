"""Evidence bundles for Nomen resolve results.

build_bundle() writes a reproducible .zip containing report.json, report.md and
manifest.sha256. Reproducible: identical inputs always yield identical bytes
(fixed zip entry timestamps, sorted members, sorted manifest, no wall-clock
stamps inside members).

report.json fields: title, notes, entities (list), summary {entities, hits}.
report.md: markdown rendering of the same payload.
manifest.sha256: sha256sum-style lines "<digest>  <name>" for report.json and
report.md only.

verify_bundle() re-hashes every manifest member and reports {"ok", "mismatches",
"files"}. Any change to a member (or a missing member, or a corrupted manifest)
is reported as a mismatch.

Known accuracy limits: a bundle is a snapshot of what Searcher returned at build
time; it is not a re-verification of the live platforms.
"""

from __future__ import annotations

import hashlib
import json
import zipfile
from typing import Any

JSON_NAME = "report.json"
MD_NAME = "report.md"
MANIFEST_NAME = "manifest.sha256"
_ZIP_DATE_TIME = (1980, 1, 1, 0, 0, 0)  # fixed stamp -> reproducible builds


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sort_entities(entities: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(
        entities,
        key=lambda e: (str(e.get("platform_id") or ""), str(e.get("platform") or "")),
    )


def _summary(entities: list[dict[str, Any]]) -> dict[str, Any]:
    hits = sum(1 for e in entities if e.get("exists") is True)
    return {"entities": len(entities), "hits": hits}


def _report_json(title: str, entities: list[dict[str, Any]], notes: str) -> bytes:
    payload: dict[str, Any] = {
        "title": title,
        "notes": notes,
        "entities": _sort_entities(entities),
        "summary": _summary(entities),
    }
    return (json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")


def _report_md(title: str, entities: list[dict[str, Any]], notes: str) -> bytes:
    summary = _summary(entities)
    lines = [
        f"# {title}",
        "",
        f"notes: {notes}",
        "",
        "## Summary",
        f"- entities: {summary['entities']}",
        f"- hits: {summary['hits']}",
        "",
        "## Entities",
        "",
        "| platform | platform_id | exists | latency_ms | profile_url | error |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for e in _sort_entities(entities):
        lines.append(
            "| {platform} | {pid} | {exists} | {lat} | {url} | {err} |".format(
                platform=e.get("platform") or "",
                pid=e.get("platform_id") or "",
                exists="yes" if e.get("exists") is True else "no",
                lat=e.get("latency_ms") or "",
                url=e.get("profile_url") or "",
                err=(e.get("error") or "").replace("|", "\\|"),
            )
        )
    lines.append("")
    return ("\n".join(lines) + "\n").encode("utf-8")


def build_bundle(out_path: str, title: str, entities: list[dict], notes: str = "") -> str:
    """Write a reproducible zip (report.json, report.md, manifest.sha256); return its path."""
    json_bytes = _report_json(title, entities, notes)
    md_bytes = _report_md(title, entities, notes)
    manifest = (
        f"{_digest(json_bytes)}  {JSON_NAME}\n"
        f"{_digest(md_bytes)}  {MD_NAME}\n"
    ).encode("utf-8")

    members = (
        (JSON_NAME, json_bytes),
        (MD_NAME, md_bytes),
        (MANIFEST_NAME, manifest),
    )
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in members:
            info = zipfile.ZipInfo(filename=name, date_time=_ZIP_DATE_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o600 << 16
            zf.writestr(info, data)
    return str(out_path)


def verify_bundle(path: str) -> dict:
    """Re-hash every manifest member. Returns {"ok", "mismatches", "files"}."""
    mismatches: list[str] = []
    files = 0
    with zipfile.ZipFile(path) as zf:
        try:
            manifest_text = zf.read(MANIFEST_NAME).decode("utf-8")
        except KeyError:
            return {"ok": False, "mismatches": ["manifest.sha256 missing"], "files": 0}
        entries = []
        for line in manifest_text.splitlines():
            line = line.strip()
            if not line:
                continue
            digest, sep, name = line.partition("  ")
            if not sep or not name:
                continue
            entries.append((digest, name))
        files = len(entries)
        for digest, name in entries:
            try:
                data = zf.read(name)
            except KeyError:
                mismatches.append(name)
                continue
            if _digest(data) != digest:
                mismatches.append(name)
    return {"ok": not mismatches, "mismatches": mismatches, "files": files}
