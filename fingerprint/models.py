"""Data models for Fingerprint."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ProfileFields:
    """Extracted profile fields from a platform. Optional fields are None if unavailable."""

    display_name: str | None = None
    username: str | None = None
    did: str | None = None
    bio: str | None = None
    description: str | None = None
    avatar_url: str | None = None
    banner_url: str | None = None
    website: str | None = None
    location: str | None = None
    followers_count: int | None = None
    following_count: int | None = None
    posts_count: int | None = None
    public_repos_count: int | None = None
    public_gists_count: int | None = None
    created_at: str | None = None
    joined_date: str | None = None
    profile_url: str | None = None
    is_private: bool | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {}
        for f in [
            "display_name",
            "username",
            "did",
            "bio",
            "description",
            "avatar_url",
            "banner_url",
            "website",
            "location",
            "followers_count",
            "following_count",
            "posts_count",
            "public_repos_count",
            "public_gists_count",
            "created_at",
            "joined_date",
            "profile_url",
            "is_private",
        ]:
            v = getattr(self, f)
            if v is not None:
                d[f] = v
        if self.extra:
            d["extra"] = self.extra
        return d


@dataclass
class SearchResult:
    """Single result from a platform checker."""

    platform_id: str
    platform_name: str
    exists: bool
    latency_ms: float = 0.0
    error: str | None = None
    profile: ProfileFields | None = None
    profile_url: str | None = None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "platform_id": self.platform_id,
            "platform_name": self.platform_name,
            "exists": self.exists,
            "latency_ms": round(self.latency_ms, 1),
        }
        if self.error:
            d["error"] = self.error
        if self.profile_url:
            d["profile_url"] = self.profile_url
        if self.profile:
            d["profile"] = self.profile.to_dict()
        return d


@dataclass
class Platform:
    """Registry entry for a platform."""

    id: str
    name: str
    url_pattern: str
    category: str
    check_method: str
    auth_required: bool = False
    auth_type: str = "none"
    api_available: bool = False
    api_endpoint: str | None = None
    api_name: str | None = None
    rate_limit: str | None = None
    tier: int = 1
    fields: list[str] = field(default_factory=list)
    notes: str | None = None
    requires_instance_list: bool = False
    domain_pattern: str | None = None


@dataclass
class SearchJob:
    """A single search operation."""

    query: str
    query_type: str = "username"  # username | email | phone | domain
    started_at: str | None = None
    completed_at: str | None = None
    duration_ms: float = 0.0
    results: list[SearchResult] = field(default_factory=list)

    @property
    def hits(self) -> list[SearchResult]:
        return [r for r in self.results if r.exists]

    @property
    def misses(self) -> list[SearchResult]:
        return [r for r in self.results if not r.exists]

    def to_dict(self) -> dict[str, Any]:
        return {
            "query": self.query,
            "query_type": self.query_type,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "duration_ms": round(self.duration_ms, 1),
            "results": [r.to_dict() for r in self.results],
        }
