"""Data search — infrastructure facts for a domain, assembled from keyless sources.

DNS (dnspython), TLS certificate identity (ssl stdlib), HTTP fingerprint (status,
server, title) and a plain port-43 WHOIS query with IANA referral. No API keys.
Everything it reports is public by definition; the card lists each record set so a
blank section means "no such record", not "we did not look".
"""
from __future__ import annotations

import asyncio
import re
import socket
import ssl
from datetime import datetime, timezone
from urllib.parse import urlparse

import dns.resolver

from fingerprint.checkers.base import AbstractBaseChecker
from fingerprint.models import ProfileFields, SearchResult

_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
_TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)


def _clean_domain(raw: str) -> str:
    d = (raw or "").strip().lower()
    d = d.replace("|", " ")
    if "@" in d and "://" not in d:
        d = d.split("@", 1)[1]
    if "://" in d:
        d = urlparse(d).hostname or d
    d = d.split("/")[0].split(":")[0].strip(".")
    return d


def _whois(domain: str, timeout: float = 6.0) -> dict:
    """Minimal port-43 WHOIS with IANA referral; returns a few parsed fields."""

    def query(server: str, q: str) -> str:
        with socket.create_connection((server, 43), timeout=timeout) as s:
            s.sendall((q + "\r\n").encode())
            chunks = []
            while True:
                buf = s.recv(4096)
                if not buf:
                    break
                chunks.append(buf)
                if sum(len(c) for c in chunks) > 200_000:
                    break
        return b"".join(chunks).decode("utf-8", "replace")

    out: dict = {}
    try:
        root = query("whois.iana.org", domain)
        m = re.search(r"^refer:\s*(\S+)", root, re.M | re.I)
        body = query(m.group(1).strip(), domain) if m else root
        # Registry servers (e.g. Verisign for .com) answer thin: domain status and a
        # pointer to the registrar's own WHOIS, which is where dates and registrant live.
        hop = re.search(r"^\s*Registrar WHOIS Server:\s*(\S+)", body, re.M | re.I)
        if hop and "(.*)" not in hop.group(1):
            try:
                deep = query(hop.group(1).strip(), domain)
                if deep and len(deep) > 60:
                    body = deep
            except Exception:
                pass
        for field, key in (
            ("Registrar", "registrar"),
            ("Creation Date", "created"),
            ("Updated Date", "updated"),
            ("Registry Expiry Date", "expires"),
            ("Registrant Organization", "registrant"),
            ("Registrant Country", "registrant_country"),
        ):
            mm = re.search(rf"^\s*{field}:\s*(.+)$", body, re.M | re.I)
            if mm:
                out.setdefault(key, mm.group(1).strip().rstrip("\r"))
        out["raw_size"] = len(body)
    except Exception as exc:
        out["error"] = f"{type(exc).__name__}: {exc}"
    return out


class DomainDataChecker(AbstractBaseChecker):
    """Domain → DNS records, TLS cert, HTTP fingerprint, WHOIS registrant basics."""

    platform_id = "domain_data"
    platform_name = "Data Search"

    def _dns(self, domain: str) -> dict:
        out: dict = {}
        for rtype in ("A", "AAAA", "MX", "NS", "TXT", "CNAME"):
            try:
                answers = dns.resolver.resolve(domain, rtype, lifetime=5)
                vals = [r.to_text().strip('"') for r in answers]
                if vals:
                    out[rtype] = vals[:12]
            except Exception:
                continue
        return out

    async def _http(self, domain: str) -> dict:
        out: dict = {}
        for scheme in ("https", "http"):
            try:
                resp = await self.get(f"{scheme}://{domain}/", headers={"User-Agent": _UA, "Accept": "text/html,*/*"})
            except Exception as exc:
                out[f"{scheme}_error"] = type(exc).__name__
                continue
            body = resp.text[:120_000]
            m = _TITLE.search(body)
            out.update({
                "scheme": scheme,
                "status": resp.status_code,
                "server": resp.headers.get("server"),
                "title": re.sub(r"\s+", " ", m.group(1)).strip()[:160] if m else None,
                "final_url": str(resp.url),
            })
            break
        return out

    def _tls(self, domain: str) -> dict:
        try:
            ctx = ssl.create_default_context()
            with socket.create_connection((domain, 443), timeout=6) as sock:
                with ctx.wrap_socket(sock, server_hostname=domain) as ssock:
                    cert = ssock.getpeercert() or {}
            subject = {k: v for tup in cert.get("subject", ()) for k, v in tup}
            issuer = {k: v for tup in cert.get("issuer", ()) for k, v in tup}
            return {
                "tls_common_name": subject.get("commonName"),
                "tls_issuer": issuer.get("organizationName") or issuer.get("commonName"),
                "tls_expires": cert.get("notAfter"),
                "tls_sans": cert.get("subjectAltName", ())[:12],
            }
        except Exception as exc:
            return {"tls_error": f"{type(exc).__name__}"}

    async def check(self, identifier: str) -> SearchResult:
        domain = _clean_domain(identifier)
        if "." not in domain or len(domain) < 4:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                error="Data Search needs a domain (e.g. example.com) or an email/URL.",
            )

        # DNS resolution, the TLS handshake and the WHOIS socket are all blocking;
        # run them off-loop so one slow registry cannot stall the whole stream.
        dns_data = await asyncio.to_thread(self._dns, domain)
        http_data = await self._http(domain)
        tls_data = await asyncio.to_thread(self._tls, domain)
        whois_data = await asyncio.to_thread(_whois, domain)

        # A registered domain can have no A record and no certificate (parked, mail
        # only). WHOIS registrar is the registration proof, so count it.
        exists = (
            bool(dns_data)
            or bool(http_data.get("status"))
            or bool(tls_data.get("tls_common_name"))
            or bool(whois_data.get("registrar"))
        )
        extra = {
            "domain": domain,
            "dns": dns_data,
            "http": http_data,
            "tls": tls_data,
            "whois": whois_data,
            "ips": dns_data.get("A", []) + dns_data.get("AAAA", []),
            "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        bits = []
        if dns_data.get("A"):
            bits.append(f"A {', '.join(dns_data['A'][:3])}")
        if dns_data.get("MX"):
            bits.append(f"{len(dns_data['MX'])} MX")
        if http_data.get("status"):
            bits.append(f"HTTP {http_data['status']}")
        if tls_data.get("tls_issuer"):
            bits.append(f"cert {tls_data['tls_issuer']}")
        if whois_data.get("registrar"):
            bits.append(whois_data["registrar"])
        if not bits:
            bits.append("no DNS, HTTP, certificate or WHOIS answer — not registered as far as public sources show")

        return SearchResult(
            platform_id=self.platform_id,
            platform_name=self.platform_name,
            exists=exists,
            profile_url=f"https://{domain}/" if exists else None,
            profile=ProfileFields(
                display_name=http_data.get("title") or domain,
                username=domain,
                website=f"https://{domain}/" if exists else None,
                bio=" · ".join(bits),
                extra=extra,
            ),
        )
