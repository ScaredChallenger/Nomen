"""Tests for the SSRF private-target guard (H1).

Run: .venv/bin/python -m pytest tests/test_ssrf_private_target.py -v
     .venv/bin/python tests/test_ssrf_private_target.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fingerprint.client import is_private_target


def test_private_rfc1918_rejected():
    for host in ("10.0.0.5", "192.168.1.1", "172.16.0.1", "172.31.255.254"):
        assert is_private_target(host) is True, host


def test_loopback_rejected():
    for host in ("127.0.0.1", "127.0.0.2", "::1"):
        assert is_private_target(host) is True, host


def test_link_local_rejected():
    for host in ("169.254.169.254", "169.254.0.1"):
        assert is_private_target(host) is True, host


def test_reserved_and_multicast_rejected():
    for host in ("240.0.0.1", "224.0.0.1"):
        assert is_private_target(host) is True, host


def test_public_ips_allowed():
    for host in ("8.8.8.8", "1.1.1.1", "9.9.9.9"):
        assert is_private_target(host) is False, host


def test_hostnames_pass_through_unresolved():
    assert is_private_target("example.com") is False
    assert is_private_target("localhost") is False
    assert is_private_target("internal.svc.cluster.local") is False


if __name__ == "__main__":
    test_private_rfc1918_rejected()
    test_loopback_rejected()
    test_link_local_rejected()
    test_reserved_and_multicast_rejected()
    test_public_ips_allowed()
    test_hostnames_pass_through_unresolved()
    print("all 7 assertions passed")
