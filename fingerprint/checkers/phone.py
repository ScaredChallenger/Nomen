"""Phone checker — E.164 normalization, offline carrier/line metadata, WhatsApp profile probe.

Two signals, both keyless:

1. Offline metadata (``phonenumbers``): whether the number is valid, its country/region,
   carrier, line type, timezones and canonical formatted variants. Authoritative, no
   network call.
2. WhatsApp public profile (``wa.me/<digits>``): that share page is server-rendered from
   the number's WhatsApp profile *when the profile is public* (business accounts, and
   personal accounts that expose name/photo). A public profile means the number is
   registered on WhatsApp. No metadata means "not exposed", NOT "unregistered" —
   WhatsApp hides closed profiles, so a miss is a known false negative. ``exists``
   therefore means "valid, allocated number"; WhatsApp state is reported separately.
"""
from __future__ import annotations

import re

import phonenumbers
from phonenumbers import PhoneNumberFormat, PhoneNumberType, carrier, geocoder
from phonenumbers import timezone as pn_timezone

from fingerprint.checkers.base import AbstractBaseChecker
from fingerprint.models import ProfileFields, SearchResult

_LINE_TYPES = {
    PhoneNumberType.MOBILE: "mobile",
    PhoneNumberType.FIXED_LINE: "fixed line",
    PhoneNumberType.FIXED_LINE_OR_MOBILE: "fixed line or mobile",
    PhoneNumberType.TOLL_FREE: "toll free",
    PhoneNumberType.PREMIUM_RATE: "premium rate",
    PhoneNumberType.SHARED_COST: "shared cost",
    PhoneNumberType.VOIP: "voip",
    PhoneNumberType.PERSONAL_NUMBER: "personal number",
    PhoneNumberType.PAGER: "pager",
    PhoneNumberType.UAN: "uan",
    PhoneNumberType.VOICEMAIL: "voicemail",
    PhoneNumberType.UNKNOWN: "unknown",
}

_WA_URL = "https://wa.me/{digits}"
_WA_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
_WA_NO_PROFILE = "Share on WhatsApp"
_OG_TITLE = re.compile(r'property="og:title" content="([^"]*)"')


class PhoneChecker(AbstractBaseChecker):
    """Phone lookup: offline number intelligence plus a WhatsApp registration probe."""

    platform_id = "phone"
    platform_name = "Phone Lookup"

    def _parse(self, raw: str) -> phonenumbers.PhoneNumber:
        """Parse any human shape of a number into a PhoneNumber.

        Accepts ``+62 812-3456-7890``, ``006281234567890`` and ``081234567890``
        (national form parsed against Indonesia unless a country code is present).
        """
        cleaned = re.sub(r"[^\d+]", "", raw or "")
        if cleaned.startswith("00"):
            cleaned = "+" + cleaned[2:]
        return phonenumbers.parse(cleaned, None if cleaned.startswith("+") else "ID")

    async def _whatsapp(self, digits: str) -> dict:
        """Probe the public WhatsApp profile for *digits* (E.164, no leading '+')."""
        url = _WA_URL.format(digits=digits)
        try:
            resp = await self.get(url, headers={"User-Agent": _WA_UA})
            html = resp.text
            status = resp.status_code
        except Exception as exc:  # network failure is not a negative result
            return {"checked": False, "error": f"{type(exc).__name__}: {exc}", "url": url}

        m = _OG_TITLE.search(html)
        title = m.group(1) if m else ""
        public = "pps.whatsapp.net" in html or (bool(title) and title != _WA_NO_PROFILE)
        return {
            "checked": True,
            "public_profile": public,
            "display_name": title if public else None,
            "business": 'content="Business Account"' in html,
            "http_status": status,
            "url": url,
        }

    async def check(self, identifier: str) -> SearchResult:
        try:
            num = self._parse(identifier)
        except phonenumbers.NumberParseException as exc:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                error=f"Cannot parse phone number: {exc}",
            )

        e164 = phonenumbers.format_number(num, PhoneNumberFormat.E164)
        valid = phonenumbers.is_valid_number(num)
        possible = phonenumbers.is_possible_number(num)
        region = phonenumbers.region_code_for_number(num) or ""
        line_type = _LINE_TYPES.get(phonenumbers.number_type(num), "unknown")
        carrier_name = carrier.name_for_number(num, "en") or None
        location = geocoder.description_for_number(num, "en") or None
        zones = list(pn_timezone.time_zones_for_number(num))
        national = phonenumbers.format_number(num, PhoneNumberFormat.NATIONAL)
        international = phonenumbers.format_number(num, PhoneNumberFormat.INTERNATIONAL)

        if not (valid or possible):
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                error=f"Not a valid {region or 'international'} number: {e164}",
                profile=ProfileFields(
                    username=e164,
                    extra={"valid": False, "possible": possible},
                ),
            )

        wa = await self._whatsapp(e164.lstrip("+"))
        wa_public = bool(wa.get("public_profile"))

        local = national.replace(" ", "")
        candidates = sorted({e164.lstrip("+"), local, local[1:] if local.startswith("0") else local})

        bio_bits = [f"{line_type} number"]
        if region:
            bio_bits.append(region)
        if carrier_name:
            bio_bits.append(carrier_name)
        if not valid:
            bio_bits.append("format only, not allocated")
        if wa_public:
            bio_bits.append(
                "WhatsApp public profile"
                + (f": {wa['display_name']}" if wa.get("display_name") else "")
            )
        elif wa.get("checked"):
            bio_bits.append("no public WhatsApp profile")
        else:
            bio_bits.append("WhatsApp probe unavailable")

        return SearchResult(
            platform_id=self.platform_id,
            platform_name=self.platform_name,
            exists=valid,
            profile_url=wa.get("url") if wa_public else None,
            profile=ProfileFields(
                username=e164,
                display_name=wa.get("display_name") or None,
                bio=" · ".join(bio_bits),
                extra={
                    "valid": valid,
                    "possible": possible,
                    "region": region,
                    "carrier": carrier_name,
                    "location": location,
                    "line_type": line_type,
                    "timezones": zones,
                    "e164": e164,
                    "national": national,
                    "international": international,
                    "handle_candidates": candidates,
                    "whatsapp": wa,
                },
            ),
        )
