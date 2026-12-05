"""Standalone Nomen CLI: resolve + watch.

Does NOT import fingerprint.cli. Resolve uses fingerprint.searcher.Searcher
directly. Exit codes: 0 ok, 1 error, 2 usage.

Usage:
    py -3.12 -m fingerprint.nomen_cli resolve <query> --type <t> [--json] [--out bundle.zip]
    py -3.12 -m fingerprint.nomen_cli watch run|list|add <query>
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from typing import Any, Sequence

from fingerprint import evidence as evidence_mod
from fingerprint.client import FingerprintClient, new_client
from fingerprint.constants import DEFAULT_TIMEOUT
from fingerprint.report import build_bundle
from fingerprint.searcher import Searcher


def _entity(result: Any) -> dict[str, Any]:
    profile = result.profile.to_dict() if result.profile else None
    return {
        "platform_id": result.platform_id,
        "platform": result.platform_name,
        "exists": result.exists,
        "latency_ms": round(result.latency_ms, 1),
        "profile_url": result.profile_url,
        "error": result.error,
        "profile": profile,
    }


def _render_table(job: Any) -> str:
    lines = [
        f"results — {job.query} ({job.query_type})",
        "-" * 66,
        f"{'platform':<18} {'exists':<7} profile_url",
        "-" * 66,
    ]
    for r in sorted(job.results, key=lambda x: (not x.exists, x.platform_id)):
        mark = "yes" if r.exists else "no"
        lines.append(f"{r.platform_name:<18} {mark:<7} {r.profile_url or ''}")
    lines.append("-" * 66)
    lines.append(
        f"{len(job.hits)} hit(s) / {len(job.results)} platforms · {job.duration_ms / 1000:.1f}s"
    )
    return "\n".join(lines)


async def _resolve(args: argparse.Namespace) -> int:
    client = new_client(timeout=DEFAULT_TIMEOUT)
    searcher = Searcher(concurrency=15, timeout=DEFAULT_TIMEOUT, client=client, query_type=args.type)
    try:
        async with searcher:
            job = await searcher.search_blocking(args.query)
    except Exception as e:
        print(f"error: resolve failed: {e!r}", file=sys.stderr)
        return 1
    finally:
        # Tier 2 platforms use Playwright; leaving Chromium open makes the
        # interpreter print "Event loop is closed" on stderr at exit.
        try:
            from fingerprint.checkers.tier2 import shutdown_browser
            await shutdown_browser()
        except Exception:
            pass

    if args.json:
        data = job.to_dict()
        # same receipts as the web stream, so machine consumers get source+time too
        if isinstance(data.get("results"), list):
            data["results"] = [evidence_mod.stamp_result(r) for r in data["results"]]
        print(json.dumps(data, indent=2, ensure_ascii=False))
    else:
        print(_render_table(job))

    if args.out:
        entities = evidence_mod.attach_to_bundle([_entity(r) for r in job.results])
        path = build_bundle(
            args.out,
            title=f"Nomen resolve — {args.query}",
            entities=entities,
            notes=f"query_type={args.type}",
        )
        print(f"bundle written: {path}", file=sys.stderr)
    return 0


def _watch(args: argparse.Namespace) -> int:
    try:
        from fingerprint import (
            watchlist,  # Lane E; absent until the integrator lands it
        )
    except Exception as e:
        print(
            f"error: watch backend unavailable (fingerprint.watchlist not importable: {e!r})",
            file=sys.stderr,
        )
        return 1
    try:
        if args.action == "list":
            for t in watchlist.targets():
                print(f"{t.get('id')}  {t.get('query_type', '?'):<10} {t.get('query', '')}")
            return 0
        if args.action == "add":
            if not args.query:
                print("error: add requires a query", file=sys.stderr)
                return 2
            res = watchlist.add(args.query, "username")
            print(f"added target {res.get('id')}: {args.query}")
            return 0
        if args.action == "run":
            if not args.query:
                print("error: run requires a query", file=sys.stderr)
                return 2
            target = next((t for t in watchlist.targets() if t.get("query") == args.query), None)
            if target is None:
                res = watchlist.add(args.query, "username")
                target = {"id": res.get("id")}
            out = asyncio.run(watchlist.run_target(int(target["id"]), timeout=DEFAULT_TIMEOUT))
            print(json.dumps(out, indent=2, ensure_ascii=False))
            return 0
        return 2
    except Exception as e:
        print(f"error: watch {args.action} failed: {e!r}", file=sys.stderr)
        return 1


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="nomen", description="Nomen resolve and watchlist CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    resolve_p = sub.add_parser("resolve", help="Resolve a query across platforms")
    resolve_p.add_argument("query", help="Username/identifier to resolve")
    resolve_p.add_argument("--type", "-t", default="username", help="Query type (default: username)")
    resolve_p.add_argument("--json", "-j", action="store_true", help="Emit raw JSON only")
    resolve_p.add_argument("--out", "-o", metavar="BUNDLE.ZIP", help="Also write an evidence bundle zip")

    watch_p = sub.add_parser("watch", help="Watchlist targets (requires fingerprint.watchlist)")
    watch_p.add_argument("action", choices=["run", "list", "add"])
    watch_p.add_argument("query", nargs="?", help="Query for add/run")

    args = parser.parse_args(argv)

    if args.command == "resolve":
        return asyncio.run(_resolve(args))
    if args.command == "watch":
        return _watch(args)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
