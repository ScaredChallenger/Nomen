"""Adobe — account existence probe (password-recovery method).

Adapted from holehe software/adobe.py (MPL-2.0). Registered accounts leak
their recovery secondary email and masked security phone in the challenge
response — rendered as extra card fields.
"""
from __future__ import annotations

import asyncio

import httpx

from fingerprint.checkers.email_probes.base import EmailProbeBase, ProbeResult
from fingerprint.models import ProfileFields


class AdobeChecker(EmailProbeBase):
    platform_id = "adobe"
    platform_name = "Adobe"
    method = "password recovery"

    async def _probe(self, email: str) -> ProbeResult:
        """Adobe's auth endpoint intermittently answers with an unparseable body
        (WAF/bot shaping), so one retry before reporting the probe as ambiguous."""
        last = await self._attempt(email)
        if last.exists is not None:
            return last
        await asyncio.sleep(1.5)
        retry = await self._attempt(email)
        return retry if retry.exists is not None else last

    async def _attempt(self, email: str) -> ProbeResult:
        headers = {
            "Accept": "application/json, text/plain, */*",
            "X-IMS-CLIENTID": "adobedotcom2",
            "Content-Type": "application/json;charset=utf-8",
            "Origin": "https://auth.services.adobe.com",
        }
        async with self._http(headers=headers) as client:
            r = await client.post(
                "https://auth.services.adobe.com/signin/v1/authenticationstate",
                headers=headers,
                json={"username": email, "accountType": "individual"},
            )
            try:
                j = r.json()
            except Exception:
                return self._ambiguous("Adobe auth state not parseable.")
            if "errorCode" in str(j.keys()):
                return self._miss()

            state = r.headers.get("x-ims-authentication-state-encrypted")
            if not state:
                return self._ambiguous("Adobe auth state header missing.")
            headers["X-IMS-Authentication-State-Encrypted"] = state
            resp = await client.get(
                "https://auth.services.adobe.com/signin/v2/challenges",
                headers=headers,
                params={"purpose": "passwordRecovery"},
            )
            try:
                ch = resp.json()
            except Exception:
                return self._ambiguous("Adobe challenges not parseable.")

        if "errorCode" in ch:
            # No challenges offered — account exists but nothing recoverable
            return self._hit()
        profile = ProfileFields()
        for key in ("secondaryEmail", "securityPhoneNumber"):
            val = ch.get(key)
            if val:
                profile.extra["recovery_email" if key == "secondaryEmail" else "security_phone"] = val
        return ProbeResult(exists=True, profile=profile)
