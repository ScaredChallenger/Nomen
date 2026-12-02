"""Output formatters — terminal table, JSON, CSV."""

from __future__ import annotations

import csv
import json
import sys
from io import StringIO
from typing import Any

from fingerprint.models import SearchJob, SearchResult


ENABLE_COLORS = sys.stdout.isatty()


def _green(text: str) -> str:
    return f"\033[32m{text}\033[0m" if ENABLE_COLORS else text


def _red(text: str) -> str:
    return f"\033[31m{text}\033[0m" if ENABLE_COLORS else text


def _dim(text: str) -> str:
    return f"\033[2m{text}\033[0m" if ENABLE_COLORS else text


def _bold(text: str) -> str:
    return f"\033[1m{text}\033[0m" if ENABLE_COLORS else text


def format_terminal(job: SearchJob) -> str:
    """Render a SearchJob as a terminal table."""
    lines: list[str] = []

    lines.append("")
    lines.append(_bold(f" results — {job.query}"))
    lines.append(_dim("─" * 70))

    # Header
    header = f"{'platform':<18} {'exists':<8} fields"
    lines.append(header)
    lines.append(_dim("─" * 70))

    for r in sorted(job.results, key=lambda x: x.latency_ms):
        exists_str = _green("✓") if r.exists else _red("✗")
        platform_str = r.platform_name[:18].ljust(18)
        fields_str = _describe_fields(r)
        lines.append(f"{platform_str} {exists_str}      {fields_str}")

    lines.append(_dim("─" * 70))

    hits = len(job.hits)
    total = len(job.results)
    duration = job.duration_ms / 1000
    lines.append(
        f"{hits} hit{_plural(hits)} / {total} platform{_plural(total)} · {duration:.1f}s"
    )
    lines.append("")

    return "\n".join(lines)


def _describe_fields(r: SearchResult) -> str:
    if not r.exists or not r.profile:
        return "—"
    parts: list[str] = []
    p = r.profile
    if p.display_name:
        parts.append(f"@{_escape(p.display_name)}" if r.platform_id == "github" else p.display_name)
    if p.username:
        parts.append(f"@{p.username}")
    if p.followers_count is not None:
        parts.append(f"{p.followers_count:,} followers")
    if p.posts_count is not None:
        parts.append(f"{p.posts_count:,} posts")
    if p.created_at:
        parts.append(f"joined {p.created_at[:10]}")
    if r.profile_url:
        parts.append(r.profile_url)
    return ", ".join(parts[:3]) if parts else "—"


def _escape(s: str) -> str:
    return s.replace("|", "\\|")


def _plural(n: int) -> str:
    return "s" if n != 1 else ""


def format_json(job: SearchJob, indent: int = 2) -> str:
    """Render a SearchJob as JSON."""
    return json.dumps(job.to_dict(), indent=indent, ensure_ascii=False)


def format_json_file(job: SearchJob, path: str, indent: int = 2) -> None:
    """Write a SearchJob as JSON to a file."""
    with open(path, "w", encoding="utf-8") as f:
        json.dump(job.to_dict(), f, indent=indent, ensure_ascii=False)


def format_csv(job: SearchJob) -> str:
    """Render a SearchJob as CSV."""
    out = StringIO()
    writer = csv.writer(out)
    writer.writerow(["platform_id", "platform_name", "exists", "latency_ms", "profile_url", "error", "profile_json"])
    for r in job.results:
        writer.writerow([
            r.platform_id,
            r.platform_name,
            r.exists,
            round(r.latency_ms, 1),
            r.profile_url or "",
            r.error or "",
            json.dumps(r.profile.to_dict() if r.profile else {}, ensure_ascii=False),
        ])
    return out.getvalue()


def format_csv_file(job: SearchJob, path: str) -> None:
    """Write a SearchJob as CSV to a file."""
    with open(path, "w", newline="", encoding="utf-8") as f:
        f.write(format_csv(job))
