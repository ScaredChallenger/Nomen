"""WHOIS netblock lookup + bounded PTR sweep.

Port-43 WHOIS: whois.iana.org referral, then the RIR, yields the CIDR holding
*ip*. A PTR sweep then walks that netblock, capped by ``limit`` addresses and
``budget_s`` seconds. DNS only — no port scans, no service probes. Fail soft.
"""
from __future__ import annotations

import asyncio
import ipaddress
import re
import socket
import time

import dns.resolver

_SOURCE = "whois"
_PTR_TIMEOUT = 2.0


def _query(server: str, payload: str, timeout: float = 8.0) -> str:
    with socket.create_connection((server, 43), timeout=timeout) as s:
        s.sendall((payload + "\r\n").encode())
        chunks = []
        total = 0
        while True:
            buf = s.recv(8192)
            if not buf:
                break
            chunks.append(buf)
            total += len(buf)
            if total > 300_000:
                break
    return b"".join(chunks).decode("utf-8", "replace")


def _whois_cidr(ip: str) -> tuple[str | None, str | None]:
    """(cidr, server) for *ip* via IANA referral then the responsible RIR."""
    try:
        root = _query("whois.iana.org", ip)
    except Exception:
        return None, None
    m = re.search(r"^refer:\s*(\S+)", root, re.M | re.I)
    if not m:
        return None, None
    server = m.group(1).strip()
    # ARIN parses "n +8.8.8.8" as a literal search term and answers "No match";
    # a bare address is accepted by ARIN and every other RIR.
    payload = ip
    try:
        body = _query(server, payload)
    except Exception:
        return None, server
    for field in ("CIDR", "cidr"):
        mm = re.search(rf"^\s*{field}:\s*(\S+)", body, re.M | re.I)
        if mm:
            try:
                ipaddress.ip_network(mm.group(1).strip(), strict=False)
                return mm.group(1).strip(), server
            except ValueError:
                continue
    # ARIN answers with NetRange ("8.8.8.0 - 8.8.8.255") and no CIDR line at all,
    # which is why 8.8.8.8 used to come back as a /32 with nothing to sweep.
    for field in ("inetnum", "NetRange"):
        mm = re.search(rf"^\s*{field}:\s*(\S+)\s*-\s*(\S+)", body, re.M | re.I)
        if not mm:
            continue
        try:
            a = ipaddress.ip_address(mm.group(1).strip())
            b = ipaddress.ip_address(mm.group(2).strip())
        except ValueError:
            continue
        nets = list(ipaddress.summarize_address_range(a, b))
        if not nets:
            continue
        # A range that is not a clean CIDR gets the tightest single network that
        # still contains the queried address, so a sweep never wanders outside it.
        target = ipaddress.ip_address(ip)
        for net in sorted(nets, key=lambda n: n.prefixlen, reverse=True):
            if target in net:
                return str(net), server
        return str(nets[0]), server
    return None, server


async def neighbours(ip: str, limit: int = 32, budget_s: float = 8.0) -> dict:
    """PTR-sweep the WHOIS netblock of *ip*.

    {"cidr", "ip", "resolved": [{"ip", "ptr"}], "checked", "source"} plus
    "error" on bad input. Never resolves more than ``limit`` addresses and
    stops when ``budget_s`` elapses.
    """
    out = {"ip": ip, "cidr": None, "resolved": [], "checked": 0, "source": _SOURCE}
    try:
        parsed = ipaddress.ip_address(ip)
    except ValueError as exc:
        return {"error": f"{type(exc).__name__}: {exc}", "ip": ip,
                "cidr": None, "resolved": [], "checked": 0, "source": _SOURCE}
    cidr, _server = await asyncio.to_thread(_whois_cidr, ip)
    if cidr:
        out["cidr"] = cidr
        network = ipaddress.ip_network(cidr, strict=False)
    else:
        net = f"{parsed}/32" if parsed.version == 4 else f"{parsed}/128"
        out["cidr"] = net
        network = ipaddress.ip_network(net, strict=False)
    resolver = dns.resolver.Resolver()
    resolver.timeout = _PTR_TIMEOUT
    resolver.lifetime = _PTR_TIMEOUT
    resolved: list[dict] = []
    checked = 0
    deadline = time.monotonic() + budget_s
    for host in network.hosts():
        if checked >= limit:
            break
        if time.monotonic() >= deadline - 0.5:
            break
        checked += 1
        host_str = str(host)
        try:
            answers = await asyncio.wait_for(
                asyncio.to_thread(
                    resolver.resolve, dns.reversename.from_address(host_str), "PTR"
                ),
                _PTR_TIMEOUT + 1.0,
            )
            resolved.append({"ip": host_str, "ptr": str(answers[0].target).rstrip(".")})
        except Exception:
            pass
    out["resolved"] = resolved
    out["checked"] = checked
    return out
