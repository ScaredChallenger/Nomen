"""Mail.ru — account existence probe (register method).

Adapted from p0z/existence-email-checker. The Mail.ru account API answers
`body.exists` true when the full email is registered. Covers the
mail.ru-family domains (mail.ru / bk.ru / inbox.ru / list.ru / internet.ru).
"""
from __future__ import annotations

import httpx

from fingerprint.checkers.email_probes.base import EmailProbeBase, ProbeResult

_MAILRU_DOMAINS = ("mail.ru", "bk.ru", "inbox.ru", "list.ru", "internet.ru")


class MailRuChecker(EmailProbeBase):
    platform_id = "mailru"
    platform_name = "Mail.ru"
    method = "register"
    last_verified = "2026-09"

    async def _probe(self, email: str) -> ProbeResult:
        local = email.split("@")[0]
        async with self._http() as client:
            for domain in _MAILRU_DOMAINS:
                full = f"{local}@{domain}"
                try:
                    resp = await client.get(
                        "https://account.mail.ru/api/v1/user/exists",
                        params={"email": full},
                    )
                    data = resp.json()
                except Exception:
                    continue
                if isinstance(data, dict) and data.get("body", {}).get("exists"):
                    return self._hit(username=local)
                if isinstance(data, dict) and "body" in data:
                    # A definitive body response means the domain responded — miss
                    return self._miss()
        return self._ambiguous("Mail.ru existence endpoint did not respond for any domain.")