"""TLS certificate inspection and cluster similarity.

One TLS handshake per host via stdlib ssl/socket: DER sha256 fingerprint,
serial, subject/issuer CN, SANs, validity window. Fail soft — network or
parse problems yield an ``error`` key, nothing is raised.
"""
from __future__ import annotations

import asyncio
import hashlib
import socket
import ssl
from datetime import datetime, timezone

_OID_CN = bytes((0x55, 0x04, 0x03))       # 2.5.4.3 commonName
_OID_SAN = bytes((0x55, 0x1D, 0x11))     # 2.5.29.17 subjectAltName
_TAG_DNSNAME = 2                      # [2] IMPLICIT IA5String (masked tag value)


def _read_tlv(buf: bytes, pos: int) -> tuple[int, bool, bytes, int]:
    """Read one DER TLV at *pos*: (tag, constructed, value, next_pos)."""
    tag = buf[pos]
    pos += 1
    constructed = bool(tag & 0x20)
    tag &= 0x1F
    length = buf[pos]
    pos += 1
    if length & 0x80:
        n = length & 0x7F
        length = int.from_bytes(buf[pos:pos + n], "big")
        pos += n
    end = pos + length
    return tag, constructed, buf[pos:end], end


def _name_attrs(name_der: bytes, oid: bytes) -> str | None:
    """First attribute value of *oid* inside a Name DER.

    Accepts either the full Name SEQUENCE or its already-unwrapped content
    (a sequence of SETs) — _read_tlv strips the outer tag, so both shapes
    reach this function depending on the caller.
    """
    try:
        tag, cons, content, _end = _read_tlv(name_der, 0)
        if tag & 0x1F == 0x10 and cons:  # SEQUENCE → content holds the SETs
            pass
        elif tag & 0x1F == 0x11 and cons:  # already-unwrapped: content starts with SETs
            content = name_der
        else:
            return None
        pos = 0
        while pos < len(content):
            _, _, set_der, pos = _read_tlv(content, pos)
            _, _, seq_der, _ = _read_tlv(set_der, 0)
            _, _, attr_oid, end = _read_tlv(seq_der, 0)  # OID bytes
            if attr_oid == oid:
                _, _, val, _ = _read_tlv(seq_der, end)   # value TLV right after OID
                return val.decode("utf-8", "replace")
    except Exception:
        return None
    return None


def _asn1_time(raw: bytes) -> str | None:
    """UTCTime / GeneralizedTime DER -> ISO 8601 UTC, or None."""
    try:
        s = raw.decode("ascii", "replace")
        if s.endswith("Z"):
            s = s[:-1]
        elif len(s) >= 5 and s[-5] in "+-":
            s = s[:-5]  # ignore zone offset
        if len(s) == 14:
            y = int(s[0:4])
            mo, d, h, mi, se = (int(s[i:i + 2]) for i in (2, 4, 6, 8, 10))
        elif len(s) == 12:
            yy = int(s[0:2])
            y = 1900 + yy if yy >= 50 else 2000 + yy
            mo, d, h, mi, se = (int(s[i:i + 2]) for i in (2, 4, 6, 8, 10))
        else:
            return None
        dt = datetime(y, mo, d, h, mi, se, tzinfo=timezone.utc)
        return dt.isoformat(timespec="seconds")
    except Exception:
        return None


def _validity(val_der: bytes) -> tuple[str | None, str | None]:
    """notBefore/notAfter from a Validity DER.

    Accepts either the full Validity SEQUENCE or its already-unwrapped content
    (two time TLVs) — _read_tlv strips the outer tag.
    """
    try:
        tag, cons, content, _ = _read_tlv(val_der, 0)
        if tag & 0x1F == 0x10 and cons:  # SEQUENCE → unwrap
            pass
        else:  # already unwrapped: val_der is the two time TLVs
            content = val_der
        tag, cons, before, pos = _read_tlv(content, 0)
        tag, cons, after, _ = _read_tlv(content, pos)
        return _asn1_time(before), _asn1_time(after)
    except Exception:
        return None, None


def _sans(tbs_der: bytes) -> list[str]:
    """Scan the TBSCertificate for extensions ([3]) and return DNS SANs.

    *tbs_der* is the already-unwrapped TBSCertificate content (a sequence of
    TLVs: version, serial, signature, issuer, subject, validity, ...,
    [3] Extensions). Walks TLVs looking for the extensions context tag.
    """
    found: list[str] = []
    try:
        pos = 0
        while pos < len(tbs_der):
            tag, cons, val, pos = _read_tlv(tbs_der, pos)
            if tag == 3 and cons:  # [3] EXPLICIT Extensions
                _, _, ext_content, _ = _read_tlv(val, 0)  # SEQUENCE of Extension
                p2 = 0
                while p2 < len(ext_content):
                    _, _, ext_der, p2 = _read_tlv(ext_content, p2)
                    _, _, oid_der, end = _read_tlv(ext_der, 0)  # OID bytes
                    if oid_der == _OID_SAN:
                        tag2, _, _, end2 = _read_tlv(ext_der, end)  # skip optional critical BOOLEAN
                        if (tag2 & 31) == 1:
                            end = end2
                        tag, cons, san_val, _ = _read_tlv(ext_der, end)  # OCTET STRING
                        _, _, san_content, _ = _read_tlv(san_val, 0)  # SEQUENCE
                        q = 0
                        while q < len(san_content):
                            gtag, _, gval, q = _read_tlv(san_content, q)
                            if gtag == _TAG_DNSNAME:
                                found.append(gval.decode("ascii", "replace"))
                return found
    except Exception:
        return found
    return found


def _parse_cert(der: bytes) -> dict:
    """Certificate DER -> dict of fingerprint-relevant fields (fail soft)."""
    out: dict = {}
    try:
        tag, cons, content, _ = _read_tlv(der, 0)
        if tag != 0x10 or not cons:  # Certificate SEQUENCE
            return {"error": "not a DER certificate SEQUENCE"}
        _, _, tbs, _ = _read_tlv(content, 0)  # TBSCertificate value
        tpos = 0
        tag, cons, _val, tpos = _read_tlv(tbs, tpos)
        if tag == 0:
            # [0] EXPLICIT version wrapper already fully consumed above
            pass
        tag, cons, serial_der, tpos = _read_tlv(tbs, tpos)
        tag, cons, _sigalg, tpos = _read_tlv(tbs, tpos)
        tag, cons, issuer_der, tpos = _read_tlv(tbs, tpos)
        tag, cons, validity_der, tpos = _read_tlv(tbs, tpos)   # validity comes before subject
        tag, cons, subject_der, _ = _read_tlv(tbs, tpos)
        out["serial"] = serial_der.hex()
        out["issuer"] = _name_attrs(issuer_der, _OID_CN)
        out["cn"] = _name_attrs(subject_der, _OID_CN)
        out["not_before"], out["not_after"] = _validity(validity_der)
        out["sans"] = _sans(tbs)
    except Exception as exc:
        out["error"] = f"der parse: {type(exc).__name__}: {exc}"
    return out


def _fetch_peer_cert(host: str, port: int, timeout: float = 10.0) -> bytes:
    """TLS handshake to *host*:port and return the peer cert as raw DER.

    Explicitly unverified context (CERT_NONE, no hostname check): this module
    fingerprints whatever certificate the peer presents; it does not validate
    trust chains, so it must not depend on a local CA bundle.
    """
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    with socket.create_connection((host, port), timeout=timeout) as sock:
        with context.wrap_socket(sock, server_hostname=host) as ssock:
            ssock.do_handshake()
            der = ssock.getpeercert(binary_form=True)
            if der is None:
                raise RuntimeError("peer presented no certificate")
            return der


async def cert_fingerprint(host: str, port: int = 443) -> dict:
    """Leaf certificate of *host*:port as a plain dict."""
    out = {"host": host, "port": port}
    try:
        der = await asyncio.wait_for(
            asyncio.to_thread(_fetch_peer_cert, host, port),
            15.0,
        )
    except Exception as exc:
        return {"error": f"{type(exc).__name__}: {exc}", "host": host, "port": port}
    out["sha256"] = hashlib.sha256(der).hexdigest()
    parsed = _parse_cert(der)
    if "error" in parsed:
        return {"error": parsed["error"], "host": host, "port": port}
    out["serial"] = parsed.get("serial")
    out["cn"] = parsed.get("cn")
    out["issuer"] = parsed.get("issuer")
    out["sans"] = parsed.get("sans") or []
    out["not_before"] = parsed.get("not_before")
    out["not_after"] = parsed.get("not_after")
    return out


def similarity(a: dict, b: dict) -> float:
    """0..1: 1.0 on identical sha256, else Jaccard over CN + SANs."""
    if a.get("sha256") and a.get("sha256") == b.get("sha256"):
        return 1.0

    def sig(d: dict) -> set[str]:
        s = set(d.get("sans") or [])
        cn = d.get("cn")
        if cn:
            s.add(cn.lower())
        return s

    A, B = sig(a), sig(b)
    if not A and not B:
        return 0.0
    return len(A & B) / len(A | B)
