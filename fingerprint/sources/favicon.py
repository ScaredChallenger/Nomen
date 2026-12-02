"""Favicon hashing — pure-Python MurmurHash3 x86_32, Shodan-compatible.

mmh3_32 is written from scratch; it must match the `mmh3` package bit for bit.
It is verified against the pip-installed reference during development and is
never imported by shipped code. Shodan represents the hash as a signed
32-bit integer: http.favicon.hash:<n>.

Fetch: one HTTP GET of the favicon, sha256 + mmh3 of the body.
Fail soft — network problems yield an ``error`` key, nothing is raised.
"""
from __future__ import annotations

import hashlib

import httpx

_UA = "Nomen/0.1 (self-hosted identity intelligence)"
_C1 = 0xCC9E2D51
_C2 = 0x1B873593


def _rotl32(x: int, r: int) -> int:
    return ((x << r) | (x >> (32 - r))) & 0xFFFFFFFF


def _fmix32(h: int) -> int:
    h ^= h >> 16
    h = (h * 0x85EBCA6B) & 0xFFFFFFFF
    h ^= h >> 13
    h = (h * 0xC2B2AE35) & 0xFFFFFFFF
    h ^= h >> 16
    return h


def mmh3_32(data: bytes, seed: int = 0) -> int:
    """MurmurHash3 x86_32 of *data*, signed 32-bit like mmh3.hash(data)."""
    h1 = seed & 0xFFFFFFFF
    nblocks = len(data) // 4
    for i in range(nblocks):
        k1 = int.from_bytes(data[i * 4:(i + 1) * 4], "little")
        k1 = (k1 * _C1) & 0xFFFFFFFF
        k1 = _rotl32(k1, 15)
        k1 = (k1 * _C2) & 0xFFFFFFFF
        h1 ^= k1
        h1 = _rotl32(h1, 13)
        h1 = (h1 * 5 + 0xE6546B64) & 0xFFFFFFFF
    tail = data[nblocks * 4:]
    k1 = 0
    if len(tail) >= 3:
        k1 ^= tail[2] << 16
    if len(tail) >= 2:
        k1 ^= tail[1] << 8
    if len(tail) >= 1:
        k1 ^= tail[0]
        k1 = (k1 * _C1) & 0xFFFFFFFF
        k1 = _rotl32(k1, 15)
        k1 = (k1 * _C2) & 0xFFFFFFFF
        h1 ^= k1
    h1 ^= len(data)
    h1 = _fmix32(h1)
    if h1 & 0x80000000:
        h1 -= 0x100000000
    return h1


def shodan_query(mmh3_value: int) -> str:
    """Shodan dork for a favicon hash (signed 32-bit)."""
    return f"http.favicon.hash:{int(mmh3_value)}"


async def fingerprint(target: str) -> dict:
    """Hash a favicon: sha256, mmh3, shodan dork, content type, byte count."""
    url = target if "://" in target else f"https://{target.strip('/')}/favicon.ico"
    out = {"url": url}
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(20.0, connect=10.0),
                                     headers={"User-Agent": _UA}) as client:
            resp = await client.get(url)
            body = resp.content
        out["sha256"] = hashlib.sha256(body).hexdigest()
        out["mmh3"] = mmh3_32(body)
        out["shodan_query"] = shodan_query(out["mmh3"])
        out["content_type"] = resp.headers.get("content-type")
        out["bytes"] = len(body)
    except Exception as exc:
        out["error"] = f"{type(exc).__name__}: {exc}"
    return out
