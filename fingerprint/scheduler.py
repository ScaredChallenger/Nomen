"""Watchlist scheduler — run the watch diff loop on an interval inside the app.

Start it with ``start(interval_hours)``; it re-reads the alerts config each tick
so enabling/disabling alerts takes effect without a restart. The sweep only runs
when alerts are enabled and at least one channel is configured, which keeps the
default install (interval 0, alerts off) completely inert.
"""

from __future__ import annotations

import asyncio
from typing import Any

from fingerprint.constants import DEFAULT_TIMEOUT

_task: asyncio.Task | None = None


def _enabled() -> bool:
    try:
        from fingerprint.alerts import config

        cfg = config()
        return bool(cfg.get("enabled")) and bool(cfg.get("ntfy_topic") or cfg.get("webhook_url"))
    except Exception:
        return False


async def _loop(interval_hours: float, stop: asyncio.Event) -> None:
    seconds = max(3600.0, interval_hours * 3600.0)
    while not stop.is_set():
        try:
            await asyncio.wait_for(stop.wait(), timeout=seconds)
            return  # stop was set while waiting
        except asyncio.TimeoutError:
            pass
        if not _enabled():
            continue
        try:
            from fingerprint.watcher import run_once

            await run_once(timeout=DEFAULT_TIMEOUT)
        except Exception:
            # a failed sweep must not kill the loop
            continue


def start(interval_hours: float) -> bool:
    """Start (or restart) the scheduler. Returns True when a loop is running."""
    global _task
    stop()
    if not interval_hours or interval_hours <= 0:
        return False
    loop = asyncio.get_event_loop()
    stop_ev = asyncio.Event()
    _task = loop.create_task(_loop(float(interval_hours), stop_ev))
    return True


def stop() -> None:
    global _task
    if _task is not None and not _task.done():
        _task.cancel()
    _task = None


def running() -> bool:
    return _task is not None and not _task.done()


def state() -> dict[str, Any]:
    return {"running": running()}
