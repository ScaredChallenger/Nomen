"""LastPass — account existence probe (register method).

The signup availability check answers the bare string "no" when the address is
already used and "ok" when it is free. Verified live 2026-11.
"""
from __future__ import annotations

from fingerprint.checkers.email_probes.base import EmailProbeBase, ProbeResult


class LastPassChecker(EmailProbeBase):
    platform_id = "lastpass"
    platform_name = "LastPass"
    method = "register"
    profile_url_base = "https://lastpass.com"

    async def _probe(self, email: str) -> ProbeResult:
        async with self._http(headers={
            "Accept": "*/*",
            "X-Requested-With": "XMLHttpRequest",
            "Referer": "https://lastpass.com/",
        }) as client:
            req = await client.get(
                "https://lastpass.com/create_account.php",
                params={"check": "avail", "skipcontent": "1", "mistype": "1", "username": email},
            )
        body = req.text.strip()
        if body == "no":
            return self._hit()
        if body in ("ok", "emailinvalid"):
            return self._miss()
        return self._ambiguous(f"LastPass answered {body[:40]!r}.")
