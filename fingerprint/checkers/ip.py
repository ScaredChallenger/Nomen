"""IP search — geolocation and network ownership for an IPv4/IPv6 address.

Input may be an IP or a hostname (the hostname is resolved first), which is the
usual case when hunting an origin: you have the name, you want the box.

Two keyless geolocation sources, plus stdlib reverse DNS and a port-43 WHOIS
netblock lookup:

* ipwho.is  — HTTPS, no key: country/region/city/postal, lat-lon, ASN, org, tz, flag
* ip-api.com — HTTP, 45 req/min, no key: reverse DNS, proxy/hosting/mobile flags
* socket.gethostbyaddr — PTR record
* whois.iana.org -> RIR referral — netblock name, CIDR, registrant

Accuracy is stated on the card. A geolocated IP is the ISP's allocation point for
that customer, typically city-level: it points at a neighbourhood, never a street
address, and should never be read as a household.
"""
from __future__ import annotations

import asyncio
import ipaddress
import re
import socket

from fingerprint.checkers.base import AbstractBaseChecker
from fingerprint.models import ProfileFields, SearchResult

_UA = "Nomen/0.1 (self-hosted identity intelligence)"
_IPV4 = re.compile(r"^\d{1,3}(\.\d{1,3}){3}$")


def _whois_ip(ip: str, timeout: float = 6.0) -> dict:
    """Port-43 WHOIS: IANA referral, then the RIR (ARIN needs an 'n +' query prefix)."""

    def query(server: str, payload: str) -> str:
        with socket.create_connection((server, 43), timeout=timeout) as s:
            s.sendall((payload + "\r\n").encode())
            chunks = []
            while True:
                buf = s.recv(8192)
                if not buf:
                    break
                chunks.append(buf)
                if sum(len(c) for c in chunks) > 300_000:
                    break
        return b"".join(chunks).decode("utf-8", "replace")

    out: dict = {}
    try:
        root = query("whois.iana.org", ip)
        m = re.search(r"^refer:\s*(\S+)", root, re.M | re.I)
        body = root
        if m:
            server = m.group(1).strip()
            payload = ip  # ARIN rejects "n +<ip>" as a literal search string
            body = query(server, payload)
        for field, key in (
            ("NetName", "netname"),
            ("netname", "netname"),
            ("OrgName", "org"),
            ("organisation", "org"),
            ("Country", "country"),
            ("country", "country"),
            ("CIDR", "cidr"),
            ("inetnum", "cidr"),
            ("descr", "descr"),
        ):
            if key in out:
                continue
            mm = re.search(rf"^\s*{field}:\s*(.+)$", body, re.M)
            if mm:
                out[key] = mm.group(1).strip()
        out["server"] = m.group(1).strip() if m else "whois.iana.org"
    except Exception as exc:
        out["error"] = f"{type(exc).__name__}: {exc}"
    return out


class IPChecker(AbstractBaseChecker):
    """IP or hostname → resolved address, geolocation, ASN/org, PTR, netblock."""

    platform_id = "ip_lookup"
    platform_name = "IP Search"

    async def _resolve(self, target: str) -> tuple[str | None, str | None]:
        """Return (ip, error). Accepts a literal address or a hostname."""
        try:
            return str(ipaddress.ip_address(target)), None
        except ValueError:
            pass
        try:
            infos = await asyncio.to_thread(socket.getaddrinfo, target, None)
        except Exception:
            return None, f"'{target}' is neither an IP address nor a resolvable hostname."
        for info in infos:
            addr = info[4][0]
            try:
                parsed = ipaddress.ip_address(addr)
            except ValueError:
                continue
            if parsed.version == 4:
                return str(parsed), None
        return (infos[0][4][0] if infos else None), None

    async def _ipwhois(self, ip: str) -> dict:
        try:
            resp = await self.get(f"https://ipwho.is/{ip}", headers={"User-Agent": _UA, "Accept": "application/json"})
            data = resp.json()
            if isinstance(data, dict) and data.get("success"):
                return {
                    "country": data.get("country"),
                    "country_code": data.get("country_code"),
                    "region": data.get("region"),
                    "city": data.get("city"),
                    "postal": data.get("postal"),
                    "latitude": data.get("latitude"),
                    "longitude": data.get("longitude"),
                    "asn": (data.get("connection") or {}).get("asn"),
                    "org": (data.get("connection") or {}).get("org"),
                    "isp": (data.get("connection") or {}).get("isp"),
                    "asn_domain": (data.get("connection") or {}).get("domain"),
                    "timezone": (data.get("timezone") or {}).get("id"),
                    "flag": (data.get("flag") or {}).get("img"),
                    "source": "ipwho.is",
                }
        except Exception as exc:
            return {"error": f"ipwho.is: {type(exc).__name__}"}
        return {}

    async def _ipapi(self, ip: str) -> dict:
        """Enrichment: reverse DNS + proxy/hosting/mobile class from ip-api (HTTP only on free tier)."""
        fields = "status,country,regionName,city,zip,lat,lon,timezone,isp,org,as,reverse,mobile,proxy,hosting"
        try:
            resp = await self.get(f"http://ip-api.com/json/{ip}?fields={fields}", headers={"User-Agent": _UA})
            data = resp.json()
            if isinstance(data, dict) and data.get("status") == "success":
                return {
                    "reverse": data.get("reverse") or None,
                    "mobile": data.get("mobile"),
                    "proxy": data.get("proxy"),
                    "hosting": data.get("hosting"),
                    "as_string": data.get("as"),
                    "source_enrichment": "ip-api.com",
                }
        except Exception:
            return {}
        return {}

    async def _ptr(self, ip: str) -> str | None:
        try:
            return await asyncio.to_thread(lambda: socket.gethostbyaddr(ip)[0])
        except Exception:
            return None

    async def check(self, identifier: str) -> SearchResult:
        target = (identifier or "").strip().strip("/")
        target = re.sub(r"^[a-z]+://", "", target, flags=re.I).split("/")[0].split("?")[0]
        if not target:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                error="Enter an IP address or a hostname.",
            )

        ip, err = await self._resolve(target)
        if not ip:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                error=err or "Could not resolve that target.",
            )

        parsed = ipaddress.ip_address(ip)
        if parsed.is_private or parsed.is_loopback or parsed.is_link_local or parsed.is_reserved:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                error=(
                    f"{ip} is a private/reserved address (RFC1918, loopback, link-local or "
                    "reserved). It has no public geolocation and is not routable from outside "
                    "its own network."
                ),
                profile=ProfileFields(username=ip, extra={"ip": ip, "private": True, "resolved_from": target}),
            )

        # Bounded fan-out: a slow RIR or a throttled geo API must not hold the card
        # open. Each source fails independently.
        geo_r, api_r, ptr_r, net_r = await asyncio.gather(
            asyncio.wait_for(self._ipwhois(ip), 8),
            asyncio.wait_for(self._ipapi(ip), 6),
            asyncio.wait_for(self._ptr(ip), 4),
            asyncio.wait_for(asyncio.to_thread(_whois_ip, ip), 8),
            return_exceptions=True,
        )
        geo = geo_r if isinstance(geo_r, dict) else {}
        enrich = api_r if isinstance(api_r, dict) else {}
        ptr = ptr_r if isinstance(ptr_r, str) else None
        net = net_r if isinstance(net_r, dict) else {}
        if not geo and not enrich:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                error=(
                    f"{ip} resolved, but both geolocation sources failed or timed out "
                    "(ipwho.is, ip-api.com). Nothing is being claimed about it."
                ),
                profile=ProfileFields(username=ip, extra={"ip": ip}),
            )

        lat = geo.get("latitude")
        lon = geo.get("longitude")
        has_geo = lat is not None and lon is not None
        city = geo.get("city")
        region = geo.get("region")
        country = geo.get("country")
        postal = geo.get("postal")
        org = geo.get("org") or net.get("org") or geo.get("isp")
        asn = geo.get("asn")

        place = ", ".join(p for p in (city, region, postal, country) if p)
        bits = []
        if place:
            bits.append(place)
        else:
            bits.append("no city-level record")
        if asn:
            bits.append(f"AS{asn}")
        if org:
            bits.append(org)
        if enrich.get("reverse") or ptr:
            bits.append(f"PTR {enrich.get('reverse') or ptr}")
        classes = [k for k in ("hosting", "proxy", "mobile") if enrich.get(k)]
        if classes:
            bits.append(" / ".join(classes))

        map_url = f"https://www.openstreetmap.org/?mlat={lat}&mlon={lon}#map=11/{lat}/{lon}" if has_geo else None
        extra = {
            "ip": ip,
            "resolved_from": target if target != ip else None,
            "version": f"IPv{parsed.version}",
            "city": city,
            "region": region,
            "postal": postal,
            "country": country,
            "country_code": geo.get("country_code"),
            "latitude": lat,
            "longitude": lon,
            "timezone": geo.get("timezone"),
            "asn": f"AS{asn}" if asn else None,
            "asn_name": geo.get("as_string"),
            "org": org,
            "isp": geo.get("isp"),
            "asn_domain": geo.get("asn_domain"),
            "flag": geo.get("flag"),
            "reverse_dns": enrich.get("reverse") or ptr,
            "hosting": enrich.get("hosting"),
            "proxy": enrich.get("proxy"),
            "mobile": enrich.get("mobile"),
            "netname": net.get("netname"),
            "netblock_org": net.get("org"),
            "netblock_cidr": net.get("cidr"),
            "netblock_country": net.get("country"),
            "whois_server": net.get("server"),
            "whois_error": net.get("error"),
            "accuracy_note": (
                "IP geolocation resolves to the ISP allocation point for that address, "
                "typically a city or neighbourhood. It is not a street address and must "
                "not be read as a household."
            ),
            "map_url": map_url,
            "sources": [s for s in ("ipwho.is", "ip-api.com", "whois") if s],
        }

        return SearchResult(
            platform_id=self.platform_id,
            platform_name=self.platform_name,
            exists=True,
            profile_url=map_url,
            profile=ProfileFields(
                display_name=city or country or ip,
                username=ip,
                location=place or None,
                bio=" · ".join(bits),
                avatar_url=geo.get("flag"),
                extra=extra,
            ),
        )
