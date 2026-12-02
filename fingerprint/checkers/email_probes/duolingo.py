"""Duolingo — user lookup by email probe.

Adapted from holehe learning/duolingo.py (MPL-2.0). The users-by-email API
returns the matching profile (username, display name, avatar) — one of the
few probes that leaks real profile fields.
"""
from __future__ import annotations

import httpx

from fingerprint.checkers.email_probes.base import EmailProbeBase, ProbeResult


class DuolingoChecker(EmailProbeBase):
    platform_id = "duolingo"
    platform_name = "Duolingo"
    method = "other"
    profile_url_base = "https://www.duolingo.com/profile/"

    async def _probe(self, email: str) -> ProbeResult:
        async with self._http() as client:
            req = await client.get(f"https://www.duolingo.com/2017-06-30/users?email={email}")
        try:
            users = req.json().get("users") or []
        except Exception:
            return self._ambiguous("Duolingo response not parseable.")
        if not users:
            return self._miss()

        u = users[0]

        def _s(v: str | None) -> str | None:
            return v.strip() if isinstance(v, str) and v.strip() else None

        username = _s(u.get("username"))
        return self._hit(
            display_name=_s(u.get("name")),
            username=username,
            avatar_url=_s(u.get("picture")),
            joined_date=(_s((u.get("joined") or "")[:10])),
            location=_s(u.get("location")),
            bio=_s(u.get("bio")),
            profile_url=(f"https://www.duolingo.com/profile/{username}" if username else None),
        )
