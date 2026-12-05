"""CLI for Fingerprint."""

from __future__ import annotations

import argparse
import asyncio
import sys
from typing import Sequence

from fingerprint import __version__
from fingerprint.client import FingerprintClient
from fingerprint.formatters import format_json_file, format_terminal
from fingerprint.registry import PLATFORMS, TIER1_PLATFORM_IDS
from fingerprint.searcher import Searcher


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="fingerprint",
        description="Personal OSINT search engine — username enumeration across platforms",
    )
    parser.add_argument("--version", action="version", version=f"fingerprint {__version__}")

    sub = parser.add_subparsers(dest="command", required=True)

    # search
    search_parser = sub.add_parser("search", help="Search a username across platforms")
    search_parser.add_argument("query", help="Username to search for")
    search_parser.add_argument(
        "--json", "-j", metavar="FILE",
        help="Export results to JSON file",
    )
    search_parser.add_argument(
        "--csv", "-c", metavar="FILE",
        help="Export results to CSV file",
    )
    search_parser.add_argument(
        "--platforms", "-p", nargs="+",
        help="Limit to specific platforms (by ID)",
    )
    search_parser.add_argument(
        "--concurrency", "-C", type=int, default=15,
        help="Parallel checker slots (default: 15)",
    )
    search_parser.add_argument(
        "--timeout", "-t", type=float, default=15.0,
        help="Per-check timeout in seconds (default: 15)",
    )
    search_parser.add_argument(
        "--query-type", "-q", choices=["username", "email", "phone"], default=None,
        help="Query type (default: auto-detect — '@' means email)",
    )


    # platforms
    sub.add_parser("platforms", help="List supported platforms")

    args = parser.parse_args(argv)

    if args.command == "platforms":
        return _cmd_platforms()

    if args.command == "search":
        return asyncio.run(_cmd_search(args))

    return 0


def _cmd_platforms() -> int:
    print("Supported platforms")
    print("─" * 50)
    print(f"{'ID':<18} {'Name':<20} {'Tier':<6} Method")
    print("─" * 50)
    tier1_ids = TIER1_PLATFORM_IDS
    for p in PLATFORMS:
        tier_str = "1" if p.id in tier1_ids else str(p.tier)
        print(f"{p.id:<18} {p.name:<20} {tier_str:<6} {p.check_method}")
    print("─" * 50)
    print(f"\nTotal: {len(PLATFORMS)} platforms registered")
    print(f"Tier 1 (ready): {len(tier1_ids)}")
    return 0


async def _cmd_search(args: argparse.Namespace) -> int:
    query = args.query
    concurrency = args.concurrency
    timeout = args.timeout
    platform_ids = args.platforms

    query_type = args.query_type or ("email" if "@" in query else "username")

    client = FingerprintClient(timeout=timeout)
    searcher = Searcher(
        concurrency=concurrency,
        timeout=timeout,
        platforms=platform_ids,
        client=client,
        query_type=query_type,
    )


    async with searcher:
        job = await searcher.search_blocking(query)

    # Output
    print(format_terminal(job))

    if args.json:
        format_json_file(job, args.json)
        print(f"✓ JSON written to {args.json}", file=sys.stderr)

    if args.csv:
        from fingerprint.formatters import format_csv_file
        format_csv_file(job, args.csv)
        print(f"✓ CSV written to {args.csv}", file=sys.stderr)

    # Exit code: non-zero if no hits found
    if not job.hits:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
