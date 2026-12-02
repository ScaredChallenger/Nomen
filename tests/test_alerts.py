"""Assert-based checks for Lane D watchlist alerts (fingerprint/alerts.py, watcher.py).

Offline: no network, no real config/state files. Run:
    PYTHONPATH= py -3.12 tests/test_alerts.py
"""

from __future__ import annotations

import asyncio
import io
import json
import sys
import tempfile
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import fingerprint.alerts as alerts  # noqa: E402
import fingerprint.watcher as watcher  # noqa: E402

failures = []


def check(label, cond, detail=""):
    if cond:
        print(f"ok   {label}")
    else:
        print(f"FAIL {label} {detail}")
        failures.append(label)


# --- point config/state at throwaway files ------------------------------
def fresh_paths():
    """Point config + state at brand-new temp files so phases cannot bleed."""
    t = Path(tempfile.mkdtemp(prefix="alerts_test_"))
    alerts.CONFIG_PATH = t / "alerts.json"
    alerts.STATE_PATH = t / "alerts_state.json"
    return t

fresh_paths()

# --- config / save_config ----------------------------------------------
c = alerts.config()
check("config default no file",
      c == {"ntfy_topic": None, "webhook_url": None, "enabled": False, "interval_hours": 0.0}, c)

saved = alerts.save_config({"ntfy_topic": "nomen-lane-d", "enabled": True})
check("save_config writes ntfy_topic + enabled",
      saved == {"ntfy_topic": "nomen-lane-d", "webhook_url": None, "enabled": True, "interval_hours": 0.0}, saved)
check("config reads back saved values",
      alerts.config() == {"ntfy_topic": "nomen-lane-d", "webhook_url": None, "enabled": True, "interval_hours": 0.0},
      alerts.config())
saved = alerts.save_config({"webhook_url": "https://example.com/hook", "enabled": False})
check("save_config merge keeps ntfy_topic",
      saved["ntfy_topic"] == "nomen-lane-d" and saved["webhook_url"] == "https://example.com/hook"
      and saved["enabled"] is False, saved)

# --- build_message ------------------------------------------------------
run = {
    "target_id": 7, "query": "alice", "run_at": "2026-12-01T19:00:00+00:00",
    "hits": 3, "total": 5, "first_run": False,
    "changes": {"added": ["github"], "removed": ["twitter"], "changed": ["gitlab"]},
}
msg = alerts.build_message(run)
check("build_message is str", isinstance(msg, str) and len(msg) > 0)
check("message carries target/query/time", "target 7" in msg and "alice" in msg
      and "2026-12-01T19:00:00+00:00" in msg, msg)
check("message carries hits/total", "hits: 3/5" in msg, msg)
check("message lists added/removed/changed",
      "added: github" in msg and "removed: twitter" in msg and "changed: gitlab" in msg, msg)
empty_msg = alerts.build_message({**run, "changes": {"added": [], "removed": [], "changed": []}})
check("message with no changes still renders", "added: —" in empty_msg and "changed: —" in empty_msg,
      empty_msg)
RUN = run

# --- fake transport ------------------------------------------------------
posts = []


def fake_post(url, payload):
    posts.append((url, payload))


alerts._post = fake_post

# --- no-config case: skipped, not error --------------------------------
fresh_paths()  # no config file at all
res = alerts.notify(RUN)
check("no-config notify skipped not error",
      res == {"sent": [], "skipped": ["alerts disabled"]} and "error" not in res, res)
check("no-config notify no network", posts == [], posts)
posts.clear()
fresh_paths()
alerts.save_config({"ntfy_topic": "nomen-lane-d", "enabled": True})

# --- no changes case ----------------------------------------------------
res = alerts.notify({**RUN, "changes": {"added": [], "removed": [], "changed": []}})
check("no-changes skipped", res == {"sent": [], "skipped": ["no changes"]}, res)
posts.clear()

# --- happy path: ntfy + webhook send ------------------------------------
alerts.save_config({"ntfy_topic": "nomen-lane-d", "webhook_url": "https://example.com/hook",
                    "enabled": True})
res = alerts.notify(run)
check("notify sends both channels",
      res == {"sent": ["ntfy", "webhook"], "skipped": []} and "error" not in res, res)
check("ntfy post url/shape", posts[0][0] == "https://ntfy.sh/nomen-lane-d"
      and posts[0][1]["target_id"] == 7 and "message" in posts[0][1], posts[0])
check("webhook post url/shape", posts[1][0] == "https://example.com/hook"
      and posts[1][1]["changes"] == run["changes"], posts[1])
posts.clear()

# --- dedupe: same diff twice in a row is skipped ------------------------
res2 = alerts.notify(run)
check("dedupe second identical diff skipped",
      res2 == {"sent": [], "skipped": ["duplicate diff"]} and "error" not in res2, res2)
check("dedupe no extra network", len(posts) == 0, posts)
posts.clear()

# --- different diff is sent again ---------------------------------------
run_b = {**run, "changes": {"added": ["mastodon"], "removed": [], "changed": []}}
res3 = alerts.notify(run_b)
check("new diff sent again", res3["sent"] == ["ntfy", "webhook"] and "error" not in res3, res3)
posts.clear()

# --- network failure is captured, not raised ----------------------------
def boom(url, payload):
    raise httpx.ConnectError("boom")

fresh_paths()
alerts.save_config({"ntfy_topic": "nomen-lane-d", "enabled": True})
alerts._post = boom
run_c = {**run, "changes": {"added": ["slack"], "removed": [], "changed": []}}
res4 = alerts.notify(run_c)
check("network failure -> error key, no raise",
      "error" in res4 and res4["error"].startswith("ntfy:") and res4["sent"] == [],
      res4)
posts.clear()
alerts._post = fake_post

# --- dry-run prints message, no network, no state mutation --------------
fresh_paths()
alerts.save_config({"ntfy_topic": "nomen-lane-d", "webhook_url": "https://example.com/hook",
                    "enabled": True})
buf = io.StringIO()
old_stdout = sys.stdout
sys.stdout = buf
try:
    res5 = alerts.notify(run_b, dry_run=True)
finally:
    sys.stdout = old_stdout
out = buf.getvalue()
check("dry-run sent echo", res5["sent"] == ["ntfy", "webhook"] and res5["skipped"] == [], res5)
check("dry-run prints ntfy + message", "DRY-RUN ntfy nomen-lane-d" in out
      and "DRY-RUN webhook https://example.com/hook" in out
      and "added: mastodon" in out, out)
check("dry-run no network", len(posts) == 0, posts)
posts.clear()
# state unchanged: same run would still be sent (not deduped by dry-run)
res6 = alerts.notify(run_b)
check("dry-run did not consume dedupe slot", res6["sent"] == ["ntfy", "webhook"], res6)
posts.clear()

# --- notify_many --------------------------------------------------------
fresh_paths()
alerts.save_config({"ntfy_topic": "nomen-lane-d", "webhook_url": "https://example.com/hook",
                    "enabled": True})
run_d = {**run, "changes": {"added": ["matrix"], "removed": [], "changed": []}}
many = alerts.notify_many([run_c, run_d, {**run, "changes": {"added": [], "removed": [],
                                                        "changed": []}}], dry_run=True)
check("notify_many aggregate shape",
      set(many) == {"results", "sent", "skipped"} and len(many["results"]) == 3, many)
check("notify_many counts", many["sent"] == 4 and many["skipped"] == 1, many)
posts.clear()

# --- watcher.run_once: notifies changed runs only, passes dry_run -------
calls = []


async def fake_run_all(timeout=15.0):
    return {
        "runs": [
            {"target_id": 1, "query": "alice", "run_at": "t", "hits": 1, "total": 1,
             "changes": {"added": ["github"], "removed": [], "changed": []}, "first_run": True},
            {"target_id": 2, "query": "bob", "run_at": "t", "hits": 0, "total": 0,
             "changes": {"added": [], "removed": [], "changed": []}, "first_run": False},
        ],
        "changed": 1,
    }


def fake_notify(run, dry_run=False):
    calls.append((run["target_id"], dry_run))
    return {"sent": ["ntfy"], "skipped": []}


watcher.watchlist.run_all = fake_run_all
alerts.notify = fake_notify
result = asyncio.run(watcher.run_once(timeout=2.0, dry_run=True))
check("run_once shape", set(result) == {"runs", "changed", "alerts"}, result)
check("run_once only changed runs alerted", calls == [(1, True)], calls)
check("run_once passes through counts", result["runs"] == 2 and result["changed"] == 1, result)

# --- CLI: --once prints + exits 0; missing mode errors -----------------
cli_calls = []


async def fake_run_once_cli(timeout=15.0, dry_run=False):
    cli_calls.append(dry_run)
    return {"runs": 3, "changed": 1, "alerts": []}


watcher.run_once = fake_run_once_cli
code = watcher.main(["--once", "--dry-run"])
check("main --once exit 0", code == 0, code)
check("main --once passes dry_run", cli_calls == [True], cli_calls)

try:
    watcher.main([])
    check("main no args errors", False, "no exception")
except SystemExit as exc:
    check("main no args SystemExit", exc.code != 0, exc.code)


# interval_hours round-trip + validation
cfg = alerts.save_config({"interval_hours": 6})
check("interval_hours round-trip", cfg["interval_hours"] == 6.0, cfg)
try:
    alerts.save_config({"interval_hours": -1})
    check("negative interval rejected", False, "no exception")
except ValueError:
    check("negative interval rejected", True, None)
try:
    alerts.save_config({"interval_hours": "abc"})
    check("non-numeric interval rejected", False, "no exception")
except ValueError:
    check("non-numeric interval rejected", True, None)

print()
print("FAILED:", failures if failures else "none")
sys.exit(1 if failures else 0)
