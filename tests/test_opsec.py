"""Assert-based checks for Lane D OPSEC egress (fingerprint/opsec.py).

Run: PYTHONPATH= py -3.12 tests/test_opsec.py
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fingerprint.opsec import EgressManager, leak_warning  # noqa: E402

failures = []


def check(label, cond, detail=""):
    if cond:
        print(f"ok   {label}")
    else:
        print(f"FAIL {label} {detail}")
        failures.append(label)


def make_manager(proxies):
    tmp = Path(tempfile.mkdtemp(prefix="opsec_test_"))
    cfg = tmp / "egress.json"
    db = tmp / "opsec.db"
    cfg.write_text(json.dumps({"proxies": proxies}), encoding="utf-8")
    mgr = EgressManager(db_path=str(db), config_path=str(cfg))
    return mgr, tmp


PROXIES = [
    {"url": "socks5://proxy1.example:1080", "label": "resi-1", "source_tags": ["ig", "tiktok"]},
    {"url": "http://proxy2.example:8080", "label": "dc-2", "source_tags": ["linkedin"]},
    {"url": "socks5://proxy3.example:1080", "label": "dc-3", "source_tags": ["ig"]},
]

# --- empty pool -------------------------------------------------------
mgr, tmp = make_manager([])
check("empty pool pick", mgr.pick("ig") == {"proxy": None, "reason": "no pool"})
check("empty pool status", mgr.status() == {"proxies": 0, "burns": 0, "active": {"burns": 0}})
shutil.rmtree(tmp, ignore_errors=True)

# --- pick with source tags -------------------------------------------
mgr, tmp = make_manager(PROXIES)
picked = mgr.pick("ig")
assert picked["proxy"] is not None
check("pick ig returns first tagged proxy", picked == {"proxy": "socks5://proxy1.example:1080", "reason": "ok"}, picked)
check("pick tag is case-insensitive", mgr.pick("IG")["proxy"] == "socks5://proxy1.example:1080")
check("pick linkedin tag", mgr.pick("linkedin")["proxy"] == "http://proxy2.example:8080")
check("pick untagged source", mgr.pick("unknown") == {"proxy": None, "reason": "no match"})
check("pick empty source", mgr.pick("") == {"proxy": None, "reason": "no match"})
shutil.rmtree(tmp, ignore_errors=True)

# --- burn then is_burned true ----------------------------------------
mgr, tmp = make_manager(PROXIES)
burn = mgr.record_burn("id_alpha", "target_beta", "leaked session", ttl_hours=24)
check("record_burn shape", isinstance(burn["id"], int) and burn["ttl_hours"] == 24 and burn["reason"] == "leaked session", burn)
check("is_burned true after record", mgr.is_burned("id_alpha", "target_beta") is True)
check("is_burned false other target", mgr.is_burned("id_alpha", "other") is False)
check("is_burned false other identity", mgr.is_burned("other", "target_beta") is False)
st = mgr.status()
check("status counts the burn", st["burns"] >= 1 and st["active"]["burns"] >= 1, st)
shutil.rmtree(tmp, ignore_errors=True)

# --- TTL expiry -------------------------------------------------------
mgr, tmp = make_manager(PROXIES)
burn = mgr.record_burn("id_x", "target_y", "expired fast", ttl_hours=0)
check("ttl=0 not burned immediately", mgr.is_burned("id_x", "target_y") is False)
check("burns() marks ttl=0 expired", mgr.burns()[0]["expired"] is True)
mgr.record_burn("id_a", "target_b", "neg", ttl_hours=-1)
check("negative ttl expired", mgr.is_burned("id_a", "target_b") is False)
shutil.rmtree(tmp, ignore_errors=True)

# --- clear_burn -------------------------------------------------------
mgr, tmp = make_manager(PROXIES)
b1 = mgr.record_burn("i1", "t1", "r1")
b2 = mgr.record_burn("i2", "t2", "r2")
check("clear_burn removes existing", mgr.clear_burn(b1["id"]) is True)
check("clear_burn false for missing id", mgr.clear_burn(99999) is False)
check("is_burned false after clear", mgr.is_burned("i1", "t1") is False)
check("other burn still alive", mgr.is_burned("i2", "t2") is True)
check("burns() excludes cleared", all(b["id"] != b1["id"] for b in mgr.burns()))
check("status after clear", mgr.status()["burns"] == 1, mgr.status())
shutil.rmtree(tmp, ignore_errors=True)

# --- status counts -----------------------------------------------------
mgr, tmp = make_manager(PROXIES)
first = mgr.record_burn("a", "x", "r1")
again = mgr.record_burn("a", "x", "r2")
other = mgr.record_burn("b", "y", "r3")
st = mgr.status()
check("re-recording a burn updates, does not duplicate",
      first["id"] == again["id"] and again.get("updated") is True, (first, again))
check("status burns == 2", st["burns"] == 2, st)
check("status proxies == 3", st["proxies"] == 3, st)
check("status active == 2", st["active"]["burns"] == 2, st)
check("separate pairs get separate rows", other["id"] != first["id"], (first, other))
shutil.rmtree(tmp, ignore_errors=True)

# --- leak_warning (stages repo config temporarily, then restores) -----
cfg_path = ROOT / "data" / "egress.json"
had = cfg_path.exists()
before = cfg_path.read_text(encoding="utf-8") if had else None
try:
    cfg_path.write_text(json.dumps({"proxies": PROXIES}), encoding="utf-8")
    w = leak_warning("socks5://proxy1.example:1080")
    check("leak low for configured proxy url", w["risk"] == "low" and "proxy" in w["note"], w)
    w = leak_warning("resi-1")
    check("leak low for configured proxy label", w["risk"] == "low", w)
finally:
    if had:
        cfg_path.write_text(before, encoding="utf-8")
    else:
        cfg_path.unlink(missing_ok=True)
w = leak_warning("direct")
check("leak high for direct", w["risk"] == "high", w)
w = leak_warning("unknown-source")
check("leak medium for unknown", w["risk"] == "medium", w)
check("leak shape", set(w) == {"source", "sees", "risk", "note"} and w["sees"] == ["client_ip", "user_agent"], w)

print()
print("FAILED:", failures if failures else "none")
sys.exit(1 if failures else 0)
