"""Freelancer.com — account existence probe (register method).

The user-check API answers 409 with EMAIL_TAKEN for a registered address and 200
for a free one. Verified live 2026-11.
"""
from __future__ import annotations

import json

from fingerprint.checkers.email_probes.base import EmailProbeBase, ProbeResult


class FreelancerChecker(EmailProbeBase):
    platform_id = "freelancer"
    platform_name = "Freelancer.com"
    method = "register"
    profile_url_base = "https://www.freelancer.com"

    async def _probe(self, email: str) -> ProbeResult:
        async with self._http(headers={
            "Accept": "application/json, text/plain, */*",
            "Content-Type": "application/json",
            "Origin": "https://www.freelancer.com",
        }) as client:
            req = await client.post(
                "https://www.freelancer.com/api/users/0.1/users/check",
                params={"compact": "true", "new_errors": "true"},
                content=json.dumps({"user": {"email": email}}),
            )
        if req.status_code == 409 and "EMAIL_TAKEN" in req.text:
            return self._hit()
        if req.status_code == 200:
            return self._miss()
        return self._ambiguous(f"Freelancer answered {req.status_code}.")
