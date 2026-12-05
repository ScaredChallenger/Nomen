"""Watchlist watcher — sweep, diff, alert.

run_once(timeout=DEFAULT_TIMEOUT) -> watchlist.run_all() then alerts.notify for every run
                          that has changes (dedupe lives in alerts.notify).
main(argv=None) -> int: --once | --interval N [--dry-run]
"""

from __future__ import annotations

import argparse
import asyncio
import time

try:
    from fingerprint import alerts, watchlist
except ImportError:  # python fingerprint/watcher.py without PYTHONPATH=. 
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from fingerprint import alerts, watchlist

from fingerprint.constants import DEFAULT_TIMEOUT


async def _shutdown_browser() -> None:
    """Tier 2 checkers launch Chromium; leaving it open makes the interpreter
    print 'Event loop is closed' at exit."""
    try:
        from fingerprint.checkers.tier2 import shutdown_browser

        await shutdown_browser()
    except Exception:
        pass


async def run_once(timeout: float = DEFAULT_TIMEOUT, dry_run: bool = False) -> dict:
    try:
        return await _run_once(timeout=timeout, dry_run=dry_run)
    finally:
        await _shutdown_browser()


async def _run_once(timeout: float = 15.0, dry_run: bool = False) -> dict:
    summary = await watchlist.run_all(timeout=timeout)
    alerted: list[dict] = []
    for run in summary.get("runs", []):
        changes = run.get("changes") or {}
        if not any(changes.values()):
            continue  # no message when a run has no changes
        alerted.append(alerts.notify(run, dry_run=dry_run))
    return {
        "runs": len(summary.get("runs", [])),
        "changed": summary.get("changed", 0),
        "alerts": alerted,
    }


def _summary_line(result: dict) -> str:
    alerts_result = result.get("alerts", [])
    sent = sum(len(a.get("sent", [])) for a in alerts_result)
    skipped = sum(len(a.get("skipped", [])) for a in alerts_result)
    errors = [a.get("error") for a in alerts_result if a.get("error")]
    err = f" errors={errors}" if errors else ""
    return (f"runs={result['runs']} changed={result['changed']} "
            f"alerts_sent={sent} alerts_skipped={skipped}{err}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="fingerprint.watcher")
    parser.add_argument("--once", action="store_true", help="run one sweep and exit")
    parser.add_argument("--interval", type=float, metavar="N",
                        help="repeat every N seconds")
    parser.add_argument("--dry-run", action="store_true",
                        help="print messages instead of sending")
    args = parser.parse_args(argv)

    if not args.once and args.interval is None:
        parser.error("specify --once or --interval N")

    def sweep() -> dict:
        return asyncio.run(run_once(timeout=DEFAULT_TIMEOUT, dry_run=args.dry_run))

    if args.once:
        result = sweep()
        print(_summary_line(result))
        return 0

    try:
        while True:
            result = sweep()
            print(_summary_line(result), flush=True)
            time.sleep(args.interval)
    except KeyboardInterrupt:
        return 0
    return 0
