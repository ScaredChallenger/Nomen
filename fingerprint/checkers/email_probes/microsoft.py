"""Microsoft / Office365 — mailbox existence probe (autodiscover method).

Adapted from holehe software/office365.py (MPL-2.0). Outlook autodiscover
returns 200 only when the mailbox exists; a random local part on the same
domain validates the domain itself first.
"""
from __future__ import annotations

import random
import string

import httpx

from fingerprint.checkers.email_probes.base import EmailProbeBase, ProbeResult


class MicrosoftChecker(EmailProbeBase):
    platform_id = "microsoft"
    platform_name = "Microsoft / Office365"
    method = "other"

    async def _probe(self, email: str) -> ProbeResult:
        headers = {
            "User-Agent": "Microsoft Office/16.0 (Windows NT 10.0; Microsoft Outlook 16.0.12026; Pro)",
            "Accept": "application/json",
        }
        domain = email.split("@")[1]
        rnd = "".join(random.choices(string.digits, k=30))

        async with self._http(headers=headers, follow_redirects=False) as client:
            # Control probe: random local part — a 200 here means the domain
            # accepts anything, so the real-email probe would be meaningless.
            ctrl = await client.get(
                f"https://outlook.office365.com/autodiscover/autodiscover.json/v1.0/{rnd}@{domain}?Protocol=Autodiscoverv1",
                headers=headers,
            )
            if ctrl.status_code == 200:
                return self._ambiguous("Domain accepts any mailbox — signal unusable.")
            real = await client.get(
                f"https://outlook.office365.com/autodiscover/autodiscover.json/v1.0/{email}?Protocol=Autodiscoverv1",
                headers=headers,
            )

        if real.status_code == 200:
            return self._hit(username=email.split("@")[0])
        return self._miss()
