"""Lane C: trust scoring for identity profiles (e.g. GitHub user payloads).

trust_score(profile) -> dict
    {"score": 0-100, "verdict": "likely_real|mixed|likely_sockpuppet",
     "signals": {"account_age_days": int|None, "has_avatar": bool, "bio_len": int,
                 "followers": int, "cross_platform": int},
     "reasoning": [str]}
    Score is a weighted sum of independently measured signals. Missing or
    unparseable fields score 0 and are noted in reasoning; the function
    never raises (fail soft).
"""

from __future__ import annotations

from datetime import datetime, timezone

REAL_THRESHOLD = 70
MIXED_FLOOR = 40

_MAX_AGE_POINTS = 25
_AVATAR_POINTS = 15
_BIO_POINTS = 15
_FOLLOWERS_POINTS = 15
_CROSS_PLATFORM_POINTS = 15
_NAME_POINTS = 10
_EMAIL_POINTS = 5

_GENERIC_NAMES = {"user", "admin", "test", "root", "none", "null", "unknown"}

_CROSS_PLATFORM_FIELDS = ("blog", "twitter_username", "twitter", "company", "location", "email")


def _parse_created_at(profile: dict) -> datetime | None:
    raw = profile.get("created_at")
    if not raw:
        return None
    try:
        value = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value
    except Exception:
        return None


def _cross_platform_count(profile: dict) -> int:
    return sum(1 for field in _CROSS_PLATFORM_FIELDS if profile.get(field))


def trust_score(profile: dict) -> dict:
    profile = profile or {}
    reasoning: list[str] = []
    score = 0

    # account age
    created = _parse_created_at(profile)
    if created is None:
        age_days = None
        reasoning.append("account_age_days=None -> +0 (created_at missing or unparseable)")
    else:
        age_days = max(0, (datetime.now(timezone.utc) - created).days)
        if age_days >= 730:
            points = _MAX_AGE_POINTS
            note = "aged account"
        elif age_days >= 180:
            points = 15
            note = "established account"
        elif age_days >= 30:
            points = 5
            note = "recent account"
        else:
            points = 0
            note = "very new account"
        score += points
        reasoning.append(f"account_age_days={age_days} -> +{points} ({note})")

    # avatar
    has_avatar = bool(profile.get("has_avatar", profile.get("avatar_url")))
    points = _AVATAR_POINTS if has_avatar else 0
    score += points
    reasoning.append(f"has_avatar={bool(has_avatar)} -> +{points}")

    # bio length
    bio = str(profile.get("bio") or "")
    bio_len = len(bio)
    if bio_len >= 100:
        points = _BIO_POINTS
    elif bio_len >= 20:
        points = 8
    elif bio_len > 0:
        points = 3
    else:
        points = 0
    score += points
    reasoning.append(f"bio_len={bio_len} -> +{points}")

    # followers
    try:
        # ProfileFields calls this followers_count; raw API payloads call it followers.
        followers = int(profile.get("followers") or profile.get("followers_count") or 0)
    except (TypeError, ValueError):
        followers = 0
    if followers >= 100:
        points = _FOLLOWERS_POINTS
    elif followers >= 10:
        points = 8
    elif followers >= 1:
        points = 3
    else:
        points = 0
    score += points
    reasoning.append(f"followers={followers} -> +{points}")

    # cross-platform presence
    cross_platform = _cross_platform_count(profile)
    if cross_platform >= 3:
        points = _CROSS_PLATFORM_POINTS
    elif cross_platform == 2:
        points = 10
    elif cross_platform == 1:
        points = 5
    else:
        points = 0
    score += points
    reasoning.append(f"cross_platform={cross_platform} -> +{points}")

    # name present
    name = str(profile.get("name") or "").strip()
    name_ok = bool(name) and name.lower() not in _GENERIC_NAMES
    points = _NAME_POINTS if name_ok else 0
    score += points
    reasoning.append(f"name={'present' if name_ok else 'absent/generic'} -> +{points}")

    # email present
    email_ok = bool(str(profile.get("email") or "").strip())
    points = _EMAIL_POINTS if email_ok else 0
    score += points
    reasoning.append(f"email={'present' if email_ok else 'absent'} -> +{points}")

    score = min(100, max(0, score))
    if score >= REAL_THRESHOLD:
        verdict = "likely_real"
    elif score >= MIXED_FLOOR:
        verdict = "mixed"
    else:
        verdict = "likely_sockpuppet"
    reasoning.append(f"total={score} -> verdict={verdict}")

    # A scraped profile often carries only a name and an avatar. Scoring that as a
    # sockpuppet is a false accusation, so the confidence of the *measurement* is
    # reported next to the band and the UI is expected to show it.
    measured = sum([
        age_days is not None,
        bool(has_avatar),
        bio_len > 0,
        followers > 0,
        cross_platform > 0,
        bool(profile.get("name")),
        bool(profile.get("email")),
    ])
    confidence = "high" if measured >= 5 else "medium" if measured >= 3 else "low"

    return {
        "score": score,
        "verdict": verdict,
        "confidence": confidence,
        "measured_signals": measured,
        "signals": {
            "account_age_days": age_days,
            "has_avatar": bool(has_avatar),
            "bio_len": bio_len,
            "followers": followers,
            "cross_platform": cross_platform,
        },
        "reasoning": reasoning + (
            [f"only {measured}/7 signals were measurable; treat the verdict as provisional"]
            if confidence == "low" else []
        ),
    }
