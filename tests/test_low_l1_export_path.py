"""Offline check: batch export path is anchored to repo root, not CWD."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import fingerprint.web.app as app_mod  # noqa: E402

failures: list[str] = []


def check(label: str, cond: bool, detail: str = "") -> None:
    if cond:
        print(f"ok   {label}")
    else:
        print(f"FAIL {label} {detail}")
        failures.append(label)


# ROOT must be defined and point at the repo root.
check(
    "app defines ROOT constant",
    hasattr(app_mod, "ROOT"),
    "ROOT missing from fingerprint/web/app.py",
)
if hasattr(app_mod, "ROOT"):
    check("app ROOT is repo root", app_mod.ROOT == ROOT, str(app_mod.ROOT))

# Neither Path("data") call site may remain (they were CWD-dependent).
src = Path(app_mod.__file__).read_text(encoding="utf-8")
check(
    "no Path('data') in batch export",
    'Path("data")' not in src,
    "Path('data') still present — export path is CWD-dependent",
)

print()
if failures:
    print(f"FAILED: {len(failures)} check(s): {failures}")
    sys.exit(1)
print(f"ALL OK: {len(failures)} failures")
sys.exit(0)
