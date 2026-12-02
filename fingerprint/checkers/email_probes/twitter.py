"""X / Twitter — account existence probe (register method).

api.twitter.com/i/users/email_available.json answers ``{"taken": true|false}``
for any address; it survived the X rebrand and needs no auth. Verified live 2026-11.
"""
from __future__ import annotations

from fingerprint.checkers.email_probes.base import EmailProbeBase, ProbeResult


class TwitterEmailChecker(EmailProbeBase):
    platform_id = "twitter_email"
    platform_name = "X / Twitter"
    method = "register"
    profile_url_base = "https://x.com"

    async def _probe(self, email: str) -> ProbeResult:
        async with self._http(headers={"Accept": "application/json"}) as client:
            req = await client.get(
                "https://api.twitter.com/i/users/email_available.json",
                params={"email": email},
            )
        if req.status_code == 429:
            return self._ambiguous("X / Twitter rate-limited the availability check.")
        try:
            taken = req.json().get("taken")
        except Exception:
            return self._ambiguous(f"X / Twitter returned {req.status_code} without JSON.")
        if taken is True:
            return self._hit()
        if taken is False:
            return self._miss()
        return self._ambiguous("X / Twitter answer had no 'taken' field.")
