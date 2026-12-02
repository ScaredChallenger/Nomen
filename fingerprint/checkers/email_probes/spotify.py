"""Spotify — account existence probe (register method).

Adapted from holehe music/spotify.py (MPL-2.0). status 20 = email taken,
status 1 = email available.
"""
from __future__ import annotations

import httpx

from fingerprint.checkers.email_probes.base import EmailProbeBase, ProbeResult


class SpotifyChecker(EmailProbeBase):
    platform_id = "spotify"
    platform_name = "Spotify"
    method = "register"

    async def _probe(self, email: str) -> ProbeResult:
        headers = {"Accept": "application/json, text/plain, */*"}
        async with self._http(headers=headers) as client:
            req = await client.get(
                "https://spclient.wg.spotify.com/signup/public/v1/account",
                headers=headers,
                params={"validate": "1", "email": email},
            )
        try:
            status = req.json().get("status")
        except Exception:
            return self._ambiguous("Spotify response not parseable.")
        if status == 20:
            return self._hit()
        if status == 1:
            return self._miss()
        return self._ambiguous(f"Spotify status {status!r} unrecognized.")
