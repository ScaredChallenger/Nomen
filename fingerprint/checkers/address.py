"""Address search — forward geocoding through OpenStreetMap Nominatim.

Nominatim is the only keyless geocoder with usable coverage, and its usage policy
allows a low request rate if you identify yourself with a real User-Agent. One
request per search, no bulk use.
"""
from __future__ import annotations

import asyncio
import time
from urllib.parse import urlencode

from fingerprint.checkers.base import AbstractBaseChecker
from fingerprint.models import ProfileFields, SearchResult

_NOMINATIM = "https://nominatim.openstreetmap.org/search"
# Nominatim allows one request per second per client; a shared module-level gate
# keeps repeated form submits from getting the node blocked.
_GATE = asyncio.Lock()
_LAST_CALL = 0.0
_MIN_INTERVAL = 1.1
# Nominatim's policy requires an identifying UA; do not swap this for a browser string.
_UA = "Nomen/0.1 (self-hosted identity intelligence; +https://github.com/)"


class AddressChecker(AbstractBaseChecker):
    """Address or place → coordinates, OSM identity, and administrative components."""

    platform_id = "address"
    platform_name = "Address Search"

    async def check(self, identifier: str) -> SearchResult:
        address = " ".join((identifier or "").replace("|", " ").split())
        if len(address) < 4:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                error="Address Search needs a street, city, state or ZIP.",
            )

        global _LAST_CALL
        async with _GATE:
            wait = _MIN_INTERVAL - (time.monotonic() - _LAST_CALL)
            if wait > 0:
                await asyncio.sleep(wait)
            _LAST_CALL = time.monotonic()

        params = urlencode({
            "q": address,
            "format": "jsonv2",
            "addressdetails": "1",
            "limit": "1",
        })
        try:
            resp = await self.get(f"{_NOMINATIM}?{params}", headers={"User-Agent": _UA, "Accept": "application/json"})
        except Exception as exc:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                error=f"Geocoder unreachable: {type(exc).__name__}",
            )
        if resp.status_code != 200:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                error=f"Geocoder answered {resp.status_code}.",
            )
        try:
            rows = resp.json()
        except Exception:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                error="Geocoder response was not JSON.",
            )
        if not rows:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                error=f"Nothing matched '{address}'.",
            )

        row = rows[0]
        parts = row.get("address") or {}
        lat, lon = row.get("lat"), row.get("lon")
        label = row.get("display_name") or address
        osm = f"{row.get('osm_type', 'node')[0].upper()}{row.get('osm_id')}" if row.get("osm_id") else None

        extra = {
            "latitude": lat,
            "longitude": lon,
            "osm": osm,
            "category": f"{row.get('category')}/{row.get('type')}",
            "bounding_box": row.get("boundingbox"),
            "country": parts.get("country"),
            "postcode": parts.get("postcode"),
            "map_url": f"https://www.openstreetmap.org/?mlat={lat}&mlon={lon}#map=17/{lat}/{lon}" if lat and lon else None,
        }
        return SearchResult(
            platform_id=self.platform_id,
            platform_name=self.platform_name,
            exists=True,
            profile_url=extra["map_url"] or f"https://www.openstreetmap.org/search?query={address}",
            profile=ProfileFields(
                display_name=label.split(",")[0],
                location=", ".join(v for v in (parts.get("city") or parts.get("town") or parts.get("village"), parts.get("state"), parts.get("country")) if v) or None,
                bio=f"{extra['category']} · {label}",
                extra=extra,
            ),
        )
