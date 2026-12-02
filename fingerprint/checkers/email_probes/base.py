"""Email probe engine — per-platform account-existence checkers.

Architecture (fingerprint.to parity): for an email identifier, each probe
hits ONE public endpoint (signup-check, password-reset, account-lookup)
whose response differs between "email registered" and "email not
registered". Probes are adapted from the open-source holehe project
(MPL-2.0, https://github.com/megadose/holehe) — technique and endpoints
only, rewritten against our checker contract.

Contract (inside EmailProbeBase):
    async def _probe(self, email) -> ProbeResult
        exists       — True/False/None (None = ambiguous, reported as miss + error)
        profile      — ProfileFields with extra["email"] always set on hits
        error        — None or a short reason (rate limit / ambiguous / blocked)
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx

from fingerprint.checkers.base import AbstractBaseChecker
from fingerprint.models import ProfileFields, SearchResult

PROBE_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


@dataclass
class ProbeResult:
    exists: bool | None
    profile: ProfileFields | None = None
    error: str | None = None
    rate_limited: bool = False


class EmailProbeBase(AbstractBaseChecker):
    """Base class for single-endpoint email probes."""

    method: str = "register"           # register | login | password recovery | other
    last_verified: str = "2026-09"     # month the endpoint signal was last confirmed
    profile_url_base: str | None = None

    async def check(self, identifier: str) -> SearchResult:
        email = identifier.strip().lower()
        if "@" not in email or "." not in email.partition("@")[2] or not email.partition("@")[0]:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                error="Invalid email address.",
            )

        try:
            result = await self._probe(email)
        except (httpx.TimeoutException, httpx.NetworkError):
            result = ProbeResult(exists=None, error="Network timeout — no signal.")
        except Exception as e:  # probe-level guard, never crash the stream
            result = ProbeResult(exists=None, error=f"Probe error: {e!r}")

        exists = bool(result.exists)
        profile = result.profile
        if exists and profile is None:
            profile = ProfileFields()
        if exists and profile is not None:
            profile.extra.setdefault("email", email)
            if self.profile_url_base:
                profile.extra.setdefault("profile_url", self.profile_url_base)

        error = result.error
        if error is None and result.rate_limited:
            error = "Ambiguous / rate-limited response — treated as miss."

        return SearchResult(
            platform_id=self.platform_id,
            platform_name=self.platform_name,
            exists=exists,
            error=error,
            profile=profile,
        )

    async def _probe(self, email: str) -> ProbeResult:  # pragma: no cover - abstract
        raise NotImplementedError

    # -- shared helpers ------------------------------------------------------

    def _http(self, **kwargs: Any) -> httpx.AsyncClient:
        """Fresh per-probe httpx client (probes need POST/cookies, unlike the
        shared GET-oriented FingerprintClient in self._client)."""
        defaults: dict[str, Any] = {
            "timeout": float(self._timeout or 15.0),
            "follow_redirects": True,
            "headers": {"User-Agent": PROBE_USER_AGENT},
        }
        defaults.update(kwargs)
        return httpx.AsyncClient(**defaults)


    def _hit(self, **profile_kwargs: Any) -> ProbeResult:
        p = ProfileFields(**profile_kwargs)
        return ProbeResult(exists=True, profile=p)

    def _miss(self) -> ProbeResult:
        return ProbeResult(exists=False)

    def _ambiguous(self, reason: str | None = None) -> ProbeResult:
        return ProbeResult(exists=None, error=reason, rate_limited=True)
