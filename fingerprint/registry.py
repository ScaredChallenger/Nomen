"""Platform registry for Fingerprint.

Defines Platform metadata for every known platform, the Tier 1 / Tier 2 ID
sets used by the CLI, and the register_checker() machinery that checkers use
to self-register at import time.
"""

from __future__ import annotations

from typing import Any

# ---------------------------------------------------------------------------
# Platform dataclass (re-declared here to keep registry.py self-contained;
# imported from models.py by the rest of the package).
# ---------------------------------------------------------------------------

from fingerprint.models import Platform as _Platform

Platform = _Platform


# ---------------------------------------------------------------------------
# Platform metadata — one Platform(...) per known platform
# ---------------------------------------------------------------------------

PLATFORMS: list[Platform] = [
    # ---- Tier 1: social ----
    Platform(
        id="github",
        name="GitHub",
        url_pattern="https://github.com/{identifier}",
        category="social",
        check_method="http",
        auth_required=False,
        auth_type="none",
        api_available=True,
        api_endpoint="https://api.github.com/users/{identifier}",
        api_name="GitHub REST API",
        rate_limit="5000/hr with token, 60/hr unauth",
        tier=1,
        fields=[
            "display_name",
            "username",
            "avatar_url",
            "bio",
            "website",
            "location",
            "followers_count",
            "following_count",
            "public_repos_count",
            "public_gists_count",
            "created_at",
            "is_private",
        ],
        notes="Has simple 200/404 signal. Optional GitHub token in GITHUB_TOKEN env var.",
    ),
    Platform(
        id="bluesky",
        name="Bluesky",
        url_pattern="https://bsky.app/profile/{identifier}",
        category="social",
        check_method="api",  # PDS XRPC/HTTP API
        auth_required=False,
        auth_type="none",
        api_available=True,
        api_endpoint="https://bsky.social/xrpc/com.atproto.repo.getRecord",
        api_name="AT Protocol PDS API",
        rate_limit="Per PDS, generous",
        tier=1,
        fields=[
            "display_name",
            "username",
            "did",
            "avatar_url",
            "bio",
            "website",
            "follower_count",
            "following_count",
            "post_count",
            "created_at",
        ],
        notes="PDS API — no auth needed. Resolves via DNS TXT _atproto.{domain}.",
    ),
    Platform(
        id="reddit",
        name="Reddit",
        url_pattern="https://old.reddit.com/user/{identifier}",
        category="social",
        check_method="http",
        auth_required=False,
        auth_type="none",
        api_available=True,
        api_endpoint="https://www.reddit.com/user/{identifier}/about.json",
        api_name="Reddit JSON API",
        rate_limit="10/sec IP, higher with OAuth",
        tier=1,
        fields=[
            "display_name",
            "username",
            "avatar_url",
            "karma",
            "post_karma",
            "comment_karma",
            "created_at",
            "is_private",
        ],
        notes="Old Reddit HTML for fallback, JSON API for data. OAuth optional.",
    ),
    Platform(
        id="medium",
        name="Medium",
        url_pattern="https://medium.com/@{identifier}",
        category="social",
        check_method="http",
        auth_required=False,
        auth_type="none",
        tier=1,
        fields=[
            "display_name",
            "username",
            "profile_url",
            "bio",
            "follower_count",
        ],
        notes="Cloudflare challenge on some pages — recheck on transient failures.",
    ),
    Platform(
        id="devto",
        name="Dev.to",
        url_pattern="https://dev.to/{identifier}",
        category="social",
        check_method="http",
        auth_required=False,
        auth_type="none",
        api_available=True,
        api_endpoint="https://dev.to/api/users/by_username?username={identifier}",
        api_name="Dev.to API",
        rate_limit="Unknown, generous",
        tier=1,
        fields=[
            "display_name",
            "username",
            "avatar_url",
            "bio",
            "website",
            "location",
            "followers_count",
            "created_at",
        ],
        notes="Clean HTTP 200/404. API gives richer data.",
    ),
    Platform(
        id="linktree",
        name="Linktree",
        url_pattern="https://linktr.ee/{identifier}",
        category="social",
        check_method="http",
        auth_required=False,
        auth_type="none",
        tier=1,
        fields=[
            "display_name",
            "username",
            "profile_url",
        ],
        notes="Title-based detection: 'Linktree' vs 'Linktree | {name}'.",
    ),
    Platform(
        id="flipboard",
        name="Flipboard",
        url_pattern="https://flipboard.com/@{identifier}",
        category="social",
        check_method="http",
        auth_required=False,
        auth_type="none",
        tier=1,
        fields=[
            "display_name",
            "username",
            "profile_url",
        ],
        notes="@handle format. Title-based detection.",
    ),
    Platform(
        id="carrd",
        name="Carrd",
        url_pattern="https://{identifier}.carrd.co",
        category="social",
        check_method="http",
        auth_required=False,
        auth_type="none",
        tier=1,
        fields=[
            "display_name",
            "username",
            "profile_url",
            "bio",
            "website",
        ],
        notes="Username-based subdomain. Custom domains also possible.",
    ),
    Platform(
        id="tumblr",
        name="Tumblr",
        url_pattern="https://{identifier}.tumblr.com",
        category="social",
        check_method="http",
        auth_required=False,
        auth_type="none",
        api_available=True,
        api_endpoint="https://api.tumblr.com/v2/blog/{identifier}.tumblr.com/posts",
        api_name="Tumblr API",
        rate_limit="Rate-limited, needs OAuth for most endpoints",
        tier=1,
        fields=[
            "display_name",
            "username",
            "avatar_url",
            "bio",
            "posts_count",
            "description",
        ],
        notes="Blog-style platform. Custom URLs mapped to blog names.",
    ),
    Platform(
        id="patreon",
        name="Patreon",
        url_pattern="https://www.patreon.com/{identifier}",
        category="social",
        check_method="http",
        auth_required=False,
        auth_type="none",
        api_available=True,
        api_endpoint="https://www.patreon.com/api/oauth2/v2/client",
        api_name="Patreon API (OAuth)",
        rate_limit="OAuth-based",
        tier=1,
        fields=[
            "display_name",
            "username",
            "avatar_url",
            "bio",
            "description",
            "profile_url",
        ],
        notes="Creator pages public without auth, but richer data needs OAuth.",
    ),
    Platform(
        id="pixiv",
        name="Pixiv",
        url_pattern="https://pixiv.net/en/users/{identifier}",
        category="social",
        check_method="http",
        auth_required=False,
        auth_type="none",
        api_available=True,
        api_endpoint="https://pixiv.net/en/api/v7/users/{identifier}/profile",
        api_name="Pixiv API",
        rate_limit="Unknown",
        tier=1,
        fields=[
            "display_name",
            "username",
            "avatar_url",
            "bio",
            "description",
            "profile_url",
            "follower_count",
            "following_count",
        ],
        notes="Clean 200/404 signal. API available for richer data.",
    ),

    # ---- Tier 1: video ----
    Platform(
        id="twitch",
        name="Twitch",
        url_pattern="https://www.twitch.tv/{identifier}",
        category="video",
        check_method="http",
        auth_required=False,
        auth_type="none",
        api_available=True,
        api_endpoint="https://id.twitch.tv/oauth2/validate",
        api_name="Twitch API (OAuth)",
        rate_limit="Rate-limited, needs OAuth for most endpoints",
        tier=1,
        fields=[
            "display_name",
            "username",
            "avatar_url",
            "bio",
            "description",
            "broadcaster_type",
            "profile_url",
        ],
        notes="Both real and fake profiles return 200; content-based detection.",
    ),
    Platform(
        id="youtube",
        name="YouTube",
        url_pattern="https://www.youtube.com/@{identifier}",
        category="video",
        check_method="http",
        auth_required=False,
        auth_type="none",
        api_available=True,
        api_endpoint="https://www.googleapis.com/youtube/v3/channels?part=snippet&forHandle={identifier}",
        api_name="YouTube Data API v3",
        rate_limit="10000 units/day, ~10000 channel reads",
        tier=1,
        fields=[
            "display_name",
            "username",
            "avatar_url",
            "profile_url",
            "banner_url",
            "description",
            "banner_count",
            "subscriber_count",
        ],
        notes="Channel handle lookup. API available for richer data.",
    ),
    Platform(
        id="vimeo",
        name="Vimeo",
        url_pattern="https://vimeo.com/{identifier}",
        category="video",
        check_method="http",
        auth_required=False,
        auth_type="none",
        tier=1,
        fields=[
            "display_name",
            "username",
            "avatar_url",
            "profile_url",
            "bio",
            "description",
            "follower_count",
        ],
        notes="Content-based detection (og:image, title). Simpler than YouTube.",
    ),

    # ---- Tier 1: audio ----
    Platform(
        id="soundcloud",
        name="SoundCloud",
        url_pattern="https://soundcloud.com/{identifier}",
        category="audio",
        check_method="http",
        auth_required=False,
        auth_type="none",
        tier=1,
        fields=[
            "display_name",
            "username",
            "avatar_url",
            "bio",
            "description",
            "profile_url",
            "track_count",
            "playlist_count",
        ],
        notes="Clean 200/404. User-specific og:image detection.",
    ),
    Platform(
        id="bandcamp",
        name="Bandcamp",
        url_pattern="https://www.bandcamp.com/{identifier}",
        category="audio",
        check_method="http",
        auth_required=False,
        auth_type="none",
        tier=1,
        fields=[
            "display_name",
            "username",
            "avatar_url",
            "bio",
            "description",
            "profile_url",
            "followers_count",
            "track_count",
        ],
        notes="Artist/label profiles. Title: '{name}'s collection | Bandcamp'.",
    ),
    Platform(
        id="discogs",
        name="Discogs",
        url_pattern="https://www.discogs.com/user/{identifier}",
        category="audio",
        check_method="http",
        auth_required=False,
        auth_type="none",
        api_available=True,
        api_endpoint="https://api.discogs.com/users/{identifier}",
        api_name="Discogs API",
        rate_limit="Per-request rate limits apply",
        tier=1,
        fields=[
            "display_name",
            "username",
            "avatar_url",
            "bio",
            "description",
            "profile_url",
            "want_count",
            "have_count",
            "list_count",
            "offers_count",
            "additions_count",
            "collection_count",
            "contributors_count",
            "purchases_count",
            "sales_count",
        ],
        notes="Web returns Cloudflare 403 for real+fake — use API route for data. "
        "Web checker: detect Cloudflare challenge → error.",
    ),
    Platform(
        id="lastfm",
        name="Last.fm",
        url_pattern="https://last.fm/user/{identifier}",
        category="audio",
        check_method="http",
        auth_required=False,
        auth_type="none",
        api_available=True,
        api_endpoint="https://ws.audioscrobbler.com/2.0/?method=user.getinfo&user={identifier}&api_key={api_key}",
        api_name="Last.fm API",
        rate_limit="Rate-limited, needs API key",
        tier=1,
        fields=[
            "display_name",
            "username",
            "avatar_url",
            "profile_url",
            "bio",
            "description",
            "playcount",
            "artist_count",
            "track_count",
            "scrobbles",
        ],
        notes="Title-based detection. API available (needs key).",
    ),

    # ---- Tier 1: creative ----
    Platform(
        id="behance",
        name="Behance",
        url_pattern="https://www.behance.net/{identifier}",
        category="creative",
        check_method="http",
        auth_required=False,
        auth_type="none",
        api_available=True,
        api_endpoint="https://www.behance.net/v2/users/{identifier}",
        api_name="Behance API",
        rate_limit="Unknown",
        tier=1,
        fields=[
            "display_name",
            "username",
            "avatar_url",
            "bio",
            "description",
            "profile_url",
            "followers_count",
            "following_count",
            "appreciation_count",
            "view_count",
            "comments_received_count",
            "collaborations_count",
        ],
        notes="Adobe-owned. Slug: `/googlean` not `/google`. HTTP 604/601.",
    ),
    Platform(
        id="dribbble",
        name="Dribbble",
        url_pattern="https://dribbble.com/{identifier}",
        category="creative",
        check_method="http",
        auth_required=False,
        auth_type="none",
        tier=1,
        fields=[
            "display_name",
            "username",
            "avatar_url",
            "bio",
            "description",
            "profile_url",
            "followers_count",
            "following_count",
        ],
        notes="Design portfolio. Clean 200/404.",
    ),
    Platform(
        id="artstation",
        name="ArtStation",
        url_pattern="https://www.artstation.com/{identifier}",
        category="creative",
        check_method="http",
        auth_required=False,
        auth_type="none",
        tier=1,
        fields=[
            "display_name",
            "username",
            "avatar_url",
            "bio",
            "description",
            "profile_url",
            "followers_count",
            "following_count",
        ],
        notes="Artist platform. Clean 200/404.",
    ),
    Platform(
        id="deviantart",
        name="DeviantArt",
        url_pattern="https://www.deviantart.com/{identifier}",
        category="creative",
        check_method="http",
        auth_required=False,
        auth_type="none",
        tier=1,
        fields=[
            "display_name",
            "username",
            "avatar_url",
            "bio",
            "description",
            "profile_url",
            "followers_count",
            "following_count",
        ],
        notes="Old platform, still active. Clean 200/404.",
    ),

    # ---- Tier 1: publishing ----
    Platform(
        id="substack",
        name="Substack",
        url_pattern="https://www.substack.com/@{identifier}",
        category="publishing",
        check_method="http",
        auth_required=False,
        auth_type="none",
        tier=1,
        fields=[
            "display_name",
            "username",
            "avatar_url",
            "bio",
            "description",
            "profile_url",
        ],
        notes="@handle format. Publication ✅ vs 404.",
    ),
    Platform(
        id="hashnode",
        name="Hashnode",
        url_pattern="https://hashnode.com/{identifier}",
        category="publishing",
        check_method="http",
        auth_required=False,
        auth_type="none",
        tier=1,
        fields=[
            "display_name",
            "username",
            "avatar_url",
            "bio",
            "description",
            "profile_url",
        ],
        notes="Dev blogging. Clean 200/404.",
    ),
    Platform(
        id="goodreads",
        name="Goodreads",
        url_pattern="https://www.goodreads.com/user/show/{identifier}",
        category="publishing",
        check_method="http",
        auth_required=False,
        auth_type="none",
        tier=1,
        fields=[
            "display_name",
            "username",
            "avatar_url",
            "bio",
            "description",
            "profile_url",
            "books_count",
            "reviews_count",
            "followers_count",
        ],
        notes="Amazon-owned, book reviews. Title-based detection.",
    ),

    # ---- Tier 1: gaming ----
    Platform(
        id="steam",
        name="Steam",
        url_pattern="https://steamcommunity.com/id/{identifier}",
        category="gaming",
        check_method="http",
        auth_required=False,
        auth_type="none",
        api_available=True,
        api_endpoint="https://api.steampowered.com/ISteamUser/ResolveVanityURL/v0001/?key={api_key}&vanityurl={identifier}",
        api_name="Steam Web API",
        rate_limit="100,000 calls/day per key",
        tier=1,
        fields=[
            "display_name",
            "username",
            "avatar_url",
            "profile_url",
            "game_count",
            "between_games_time",
            "time_logged_in",
            "last_logoff",
            "location",
            "trade_url",
            "is_private",
        ],
        notes="Vanity URL HTTP check. API available (needs key).",
    ),
    Platform(
        id="gitlab",
        name="GitLab",
        url_pattern="https://gitlab.com/{identifier}",
        category="developer",
        check_method="http",
        auth_required=False,
        auth_type="none",
        api_available=True,
        api_endpoint="https://gitlab.com/api/v4/users/{identifier}",
        api_name="GitLab API",
        rate_limit="Per-IP rate limits",
        tier=1,
        fields=[
            "display_name",
            "username",
            "avatar_url",
            "bio",
            "description",
            "profile_url",
            "website",
            "location",
            "is_private",
        ],
        notes="Similar to GitHub. Clean 200/404.",
    ),

    # ---- Tier 1: infrastructure ----
    Platform(
        id="domain",
        name="Domain",
        url_pattern="https://{identifier}",
        category="infrastructure",
        check_method="http",
        auth_required=False,
        auth_type="none",
        tier=1,
        fields=[
            "display_name",
            "username",
            "profile_url",
            "website",
        ],
        notes="DNS + HTTP HEAD. TLD variants checked (.com/.net/.org/.io).",
        domain_pattern=True,
    ),

    # ---- Tier 1: travel ----
    Platform(
        id="tripadvisor",
        name="TripAdvisor",
        url_pattern="https://www.tripadvisor.com/Profile/{identifier}",
        category="travel",
        check_method="http",
        auth_required=False,
        auth_type="none",
        tier=1,
        fields=[
            "display_name",
            "username",
            "avatar_url",
            "profile_url",
            "bio",
        ],
        notes="Reviewer profiles. Clean 200/404.",
    ),

    # ---- Tier 1: other ----
    Platform(
        id="somethingawful",
        name="Something Awful",
        url_pattern="https://somethingawful.com/forum/profile/{identifier}",
        category="community",
        check_method="http",
        auth_required=False,
        auth_type="none",
        tier=1,
        fields=[
            "display_name",
            "username",
            "avatar_url",
            "bio",
            "description",
            "profile_url",
            "post_count",
            "favorite_count",
            "join_date",
            "forum_title",
        ],
        notes="Old forum, still active in some communities.",
    ),
    Platform(
        id="itchio",
        name="itch.io",
        url_pattern="https://itch.io/{identifier}",
        category="gaming",
        check_method="http",
        auth_required=False,
        auth_type="none",
        tier=1,
        fields=[
            "display_name",
            "username",
            "avatar_url",
            "bio",
            "description",
            "profile_url",
            "game_count",
            "follower_count",
            "following_count",
            "location",
        ],
        notes="Indie game marketplace.",
    ),



    # ---- Added broken URL platforms — checkers written, registry entries added (Sep 2026) ----
    Platform(
        id="blogger",
        name="Blogger",
        url_pattern="https://www.blogger.com/profile/{identifier}",
        category="publishing",
        check_method="http",
        tier=1,
        auth_required=False,
        auth_type="none",
        fields=["display_name", "username", "avatar_url", "bio", "profile_url"],
        notes="Vanity profile URLs; may redirect. Checker handles 404 gracefully.",
    ),
    Platform(
        id="gamejolt",
        name="Game Jolt",
        url_pattern="https://gamejolt.com/{identifier}",
        category="gaming",
        check_method="http",
        tier=1,
        auth_required=False,
        auth_type="none",
        fields=["display_name", "username", "avatar_url", "bio", "profile_url"],
        notes="Profile URLs vary; checker tries multiple patterns.",
    ),
    Platform(
        id="wordpress",
        name="WordPress.com",
        url_pattern="https://{identifier}.wordpress.com",
        category="publishing",
        check_method="http",
        tier=1,
        auth_required=False,
        auth_type="none",
        fields=["display_name", "username", "avatar_url", "bio", "profile_url"],
        notes="Vanity URLs; site directory lookup as fallback.",
    ),
    Platform(
        id="mixcloud",
        name="Mixcloud",
        url_pattern="https://www.mixcloud.com/{identifier}",
        category="audio",
        check_method="http",
        tier=1,
        auth_required=False,
        auth_type="none",
        fields=["display_name", "username", "avatar_url", "bio", "posts_count", "profile_url"],
        notes="Similar real/fake response; checker uses profile-content signals.",
    ),
    Platform(
        id="strava",
        name="Strava",
        url_pattern="https://www.strava.com/athletes/{identifier}",
        category="fitness",
        check_method="http",
        tier=1,
        auth_required=False,
        auth_type="none",
        fields=["display_name", "username", "avatar_url", "bio", "followers_count", "posts_count", "profile_url"],
        notes="Requires numeric athlete ID; username-to-ID resolution not implemented.",
    ),
    # ---- Tier 2: social platforms (checkers in tier2.py) ----
    # twitter and instagram: added to PLATFORMS list so get_platform() works
    # for CLI --platforms flag. tiktok/linkedin/facebook entries already
    # exist in the tier2 stub section below.

    Platform(
        id="twitter",
        name="Twitter / X",
        url_pattern="https://x.com/{identifier}",
        category="social",
        check_method="http",
        auth_required=False,
        auth_type="none",
        tier=2,
        fields=[
            "display_name",
            "username",
            "avatar_url",
            "bio",
            "description",
            "followers_count",
            "profile_url",
        ],
        notes="HTTP works: 404 'User Profile Not Found - X' for non-existent, "
        "200 + og:title for real profiles. Checker: TwitterXChecker in tier2.py. "
        "Cloudflare may intermittently challenge.",
    ),
    Platform(
        id="instagram",
        name="Instagram",
        url_pattern="https://www.instagram.com/{identifier}/",
        category="social",
        check_method="http_js",
        auth_required=False,
        auth_type="none",
        tier=2,
        fields=[
            "display_name",
            "username",
            "avatar_url",
            "bio",
            "description",
            "profile_url",
        ],
        notes="JS required: HTTP returns identical 200 for real and fake. "
        "Checker: InstagramChecker in tier2.py. Playwright renders the page; "
        "404 page text 'This page isn't available right now' → not exists. "
        "Private profiles may show login wall.",
    ),

    # ---- Tier 2 stub entries (checkers in tier2.py) ----
    # NOTE: these are the ones that have checkers in tier2.py.
    # tiktok, linkedin, facebook entries are written inline in tier2.py
    # because they need the full Platform object at import time for
    # platform_id/platform_name — but they are also duplicated here
    # for registry.py's PLATFORMS list so get_platform() works.

    Platform(
        id="tiktok",
        name="TikTok",
        url_pattern="https://www.tiktok.com/@{identifier}",
        category="social",
        check_method="http_js",  # Playwright renders JS shell; content check for 404 signal
        auth_required=False,
        auth_type="none",
        tier=2,
        fields=[
            "display_name",
            "username",
            "avatar_url",
            "bio",
            "description",
            "profile_url",
        ],
        notes="Social short-video platform. Profile URL: `tiktok.com/@{username}`. "
        "Checker: Playwright JS render. Username pixel has public creator info, "
        "but individual profiles behind anti-bot.",
    ),
    Platform(
        id="linkedin",
        name="LinkedIn",
        url_pattern="https://www.linkedin.com/in/{identifier}",
        category="professional",
        check_method="http_js",  # Playwright renders JS shell; reCAPTCHA detection, limited by design
        auth_required=False,
        auth_type="none",
        tier=2,
        fields=[
            "display_name",
            "username",
            "avatar_url",
            "bio",
            "location",
            "profile_url",
            "headline",
        ],
        notes="Professional networking platform. Public data harvest unreliable — "
        "reCAPTCHA heavily blocks headless browsers. Checker: Playwright (limited).",
    ),
    Platform(
        id="facebook",
        name="Facebook",
        url_pattern="https://www.facebook.com/{identifier}",
        category="social",
        check_method="http_js",  # Playwright renders JS shell; login wall detection, aggressive bot protection
        auth_required=False,
        auth_type="none",
        tier=2,
        fields=[
            "display_name",
            "username",
            "avatar_url",
            "bio",
            "description",
            "profile_url",
        ],
        notes="Social networking platform. Aggressive bot detection; many profiles "
        "private. Username pixel only — pages (`facebook.com/{page-name}`) not covered.",
    ),

    # ---- Email / Phone enumeration (v1 feature — skeleton + Gravatar for email) ----
    Platform(
        id="email",
        name="Email Lookup",
        url_pattern="https://gravatar.com/avatar/{identifier}",
        category="enumeration",
        check_method="http",
        auth_required=False,
        auth_type="none",
        tier=1,
        fields=[
            "display_name",
            "username",
            "avatar_url",
            "bio",
            "profile_url",
        ],
        notes="Gravatar avatar lookup (free, no auth). Email format validated; MD5 hash of trimmed lowercase email used for Gravatar URL. 200 = avatar present (hit); 404 = no avatar (miss).",
    ),
    Platform(
        id="phone",
        name="Phone Lookup",
        url_pattern="https://wa.me/{identifier}",
        category="enumeration",
        check_method="http",
        auth_required=False,
        auth_type="none",
        tier=1,
        fields=[
            "display_name",
            "username",
            "bio",
            "profile_url",
        ],
        notes="Offline E.164/region/carrier/line-type metadata (phonenumbers) plus a WhatsApp public-profile probe on wa.me. Positive-only: private WhatsApp profiles are not exposed.",
    ),
    # ---- IP lookup tab ----
    Platform(
        id="ip_lookup", name="IP Search",
        url_pattern="https://ipwho.is/{identifier}",
        category="infrastructure", check_method="api", tier=1,
        fields=["display_name", "username", "location", "bio"],
        notes="IP or hostname -> geolocation (ipwho.is + ip-api.com), ASN/org, PTR, and port-43 WHOIS netblock. Coordinates are ISP-level, never a street address.",
    ),    # ---- People / address / data lookup tabs ----
    Platform(
        id="people", name="People Search",
        url_pattern="https://github.com/{identifier}",
        category="enumeration", check_method="probe", tier=1,
        fields=["display_name", "username", "location", "bio", "profile_url"],
        notes="Name -> handle candidates (firstlast, first.last, f.last, ...) -> GitHub/Reddit/Dev.to JSON identity endpoints. No paid people-search API involved.",
    ),
    Platform(
        id="address", name="Address Search",
        url_pattern="https://www.openstreetmap.org/search?query={identifier}",
        category="enumeration", check_method="api", tier=1,
        fields=["display_name", "location", "bio", "profile_url"],
        notes="Forward geocode via OSM Nominatim (keyless, one request per search). Returns coordinates, OSM identity and administrative parts.",
    ),
    Platform(
        id="domain_data", name="Data Search",
        url_pattern="https://{identifier}",
        category="infrastructure", check_method="api", tier=1,
        fields=["display_name", "username", "website", "bio"],
        notes="Domain infrastructure card: DNS record sets, TLS certificate identity, HTTP fingerprint and port-43 WHOIS registrar basics.",
    ),
    # ---- Email probes (per-platform account-existence checks) ----
    Platform(
        id="microsoft", name="Microsoft / Office365",
        url_pattern="https://outlook.office365.com/",
        category="email_probe", check_method="probe", tier=1,
        fields=["email"],
        notes="Mailbox existence via autodiscover endpoint with random-local-part control probe. Verified live 2026-11.",
    ),
    Platform(
        id="adobe", name="Adobe",
        url_pattern="https://auth.services.adobe.com/",
        category="email_probe", check_method="probe", tier=1,
        fields=["email", "recovery_email", "security_phone"],
        notes="Password-recovery challenge probe; may leak secondary email + masked phone.",
    ),
    Platform(
        id="spotify", name="Spotify",
        url_pattern="https://spclient.wg.spotify.com/",
        category="email_probe", check_method="probe", tier=1,
        fields=["email"],
        notes="Signup validate endpoint; status 20 = taken.",
    ),
    Platform(
        id="duolingo", name="Duolingo",
        url_pattern="https://www.duolingo.com/",
        category="email_probe", check_method="probe", tier=1,
        fields=["email", "display_name", "username", "avatar_url", "joined_date", "location"],
        notes="Users-by-email API leaks full profile fields.",
    ),
    Platform(
        id="mailru", name="Mail.ru",
        url_pattern="https://account.mail.ru/",
        category="email_probe", check_method="probe", tier=1,
        fields=["email", "username"],
        notes="Account API user/exists probe; body.exists = registered. Covers mail.ru-family domains (p0z-derived).",
    ),
    Platform(
        id="twitter_email", name="X / Twitter",
        url_pattern="https://api.twitter.com/i/users/email_available.json",
        category="email_probe", check_method="probe", tier=1,
        fields=["email"],
        notes="email_available JSON check; taken=true = registered. Endpoint verified live 2026-11.",
    ),
    Platform(
        id="lastpass", name="LastPass",
        url_pattern="https://lastpass.com/create_account.php",
        category="email_probe", check_method="probe", tier=1,
        fields=["email"],
        notes="create_account.php?check=avail answers 'no' when the address is taken, 'ok' when free. Verified live 2026-11.",
    ),
    Platform(
        id="freelancer", name="Freelancer.com",
        url_pattern="https://www.freelancer.com/api/users/0.1/users/check",
        category="email_probe", check_method="probe", tier=1,
        fields=["email"],
        notes="User-check API; 409 EMAIL_TAKEN = registered, 200 = available. Verified live 2026-11.",
    ),
]


# ---------------------------------------------------------------------------
# Tier subsets — used by CLI --platforms / default search
# ---------------------------------------------------------------------------

# Email probe run order — Gmail first (primary card), then platform probes
EMAIL_PROBE_PLATFORM_IDS: list[str] = [
    "microsoft",
    "spotify",
    "adobe",
    "duolingo",
    "mailru",
    "twitter_email",
    "lastpass",
    "freelancer",
]

TIER1_PLATFORM_IDS: set[str] = {
    "github",
    "bluesky",
    "reddit",
    "medium",
    "devto",
    "linktree",
    "flipboard",
    "carrd",
    "tumblr",
    "patreon",
    "pixiv",
    "twitch",
    "youtube",
    "vimeo",
    "soundcloud",
    "lastfm",
    "behance",
    "dribbble",
    "artstation",
    "deviantart",
    "substack",
    "hashnode",
    "goodreads",
    "steam",
    "gitlab",
    "domain",
    "tripadvisor",
    "itchio",
    "somethingawful",
    "blogger",
    "gamejolt",
    "wordpress",
    "strava",
    "bandcamp",
    "discogs",
    "mixcloud",
    "email",
    "phone",
}

TIER2_PLATFORM_IDS: set[str] = {
    "tiktok",
    "linkedin",
    "facebook",
    "twitter",
    "instagram",
}


# ---------------------------------------------------------------------------
# Checker registration
# ---------------------------------------------------------------------------

CHECKER_CLASSES: dict[str, type] = {}


def register_checker(platform_id: str) -> Any:
    """Decorator that registers a checker class for *platform_id*.

    Usage in a checker module::

        from fingerprint.registry import register_checker

        class MyChecker(AbstractBaseChecker):
            platform_id = "myplatform"
            ...

        register_checker(MyChecker.platform_id)(MyChecker)

    Or with the decorator syntax::

        @register_checker("myplatform")
        class MyChecker(AbstractBaseChecker):
            ...
    """
    registry: dict[str, type] = CHECKER_CLASSES

    def decorator(cls: type) -> type:
        registry[platform_id] = cls
        return cls

    return decorator


def get_checker_class(platform_id: str) -> type:
    """Return the checker class registered for *platform_id*.

    Raises ValueError if no checker is registered for the platform.
    """
    if platform_id not in CHECKER_CLASSES:
        raise ValueError(f"No checker registered for platform '{platform_id}'")
    return CHECKER_CLASSES[platform_id]


def get_platform(platform_id: str) -> Platform:
    """Return the Platform metadata object for *platform_id*.

    Raises ValueError if the platform is not in the registry.
    """
    for p in PLATFORMS:
        if p.id == platform_id:
            return p
    raise ValueError(f"Unknown platform '{platform_id}'")


def get_platforms_by_tier(tier: int) -> list[Platform]:
    """Return all Platform entries at *tier*."""
    return [p for p in PLATFORMS if p.tier == tier]


def get_platform_ids_by_tier(tier: int) -> set[str]:
    """Return platform IDs at *tier*."""
    return {p.id for p in PLATFORMS if p.tier == tier}


def all_platform_ids() -> list[str]:
    """Return all platform IDs in registry definition order."""
    return [p.id for p in PLATFORMS]


# ---------------------------------------------------------------------------
# Trigger checker registration on import of this package
# ---------------------------------------------------------------------------
# Importing fingerprint.checkers runs checkers/__init__.py, which calls
# register_checker() for every checker, populating CHECKER_CLASSES.
import fingerprint.checkers  # noqa: E402, F401
