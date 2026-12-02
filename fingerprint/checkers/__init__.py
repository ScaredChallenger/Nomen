"""Checker package — imports all checkers and registers them."""

from fingerprint.checkers.base import AbstractBaseChecker
from fingerprint.registry import register_checker

# Import each checker to trigger registration
from fingerprint.checkers.github import GitHubChecker  # noqa: F401
from fingerprint.checkers.bluesky import BlueskyChecker  # noqa: F401
from fingerprint.checkers.reddit import RedditChecker  # noqa: F401
from fingerprint.checkers.medium import MediumChecker  # noqa: F401
from fingerprint.checkers.devto import DevToChecker  # noqa: F401
from fingerprint.checkers.twitch import TwitchChecker  # noqa: F401
from fingerprint.checkers.youtube import YouTubeChecker  # noqa: F401
from fingerprint.checkers.steam import SteamChecker  # noqa: F401
from fingerprint.checkers.soundcloud import SoundCloudChecker  # noqa: F401
from fingerprint.checkers.behance import BehanceChecker  # noqa: F401
from fingerprint.checkers.vimeo import VimeoChecker  # noqa: F401
from fingerprint.checkers.linktree import LinktreeChecker  # noqa: F401
from fingerprint.checkers.carrd import CarrdChecker  # noqa: F401
from fingerprint.checkers.domain import DomainChecker  # noqa: F401
from fingerprint.checkers.gitlab import GitLabChecker  # noqa: F401
from fingerprint.checkers.hashnode import HashnodeChecker  # noqa: F401
from fingerprint.checkers.substack import SubstackChecker  # noqa: F401
from fingerprint.checkers.dribbble import DribbbleChecker  # noqa: F401
from fingerprint.checkers.artstation import ArtStationChecker  # noqa: F401
from fingerprint.checkers.deviantart import DeviantArtChecker  # noqa: F401
from fingerprint.checkers.goodreads import GoodreadsChecker  # noqa: F401
from fingerprint.checkers.lastfm import LastFMChecker  # noqa: F401
from fingerprint.checkers.tumblr import TumblrChecker  # noqa: F401
from fingerprint.checkers.flipboard import FlipboardChecker  # noqa: F401
from fingerprint.checkers.tripadvisor import TripAdvisorChecker  # noqa: F401
from fingerprint.checkers.patreon import PatreonChecker  # noqa: F401
from fingerprint.checkers.pixiv import PixivChecker  # noqa: F401
from fingerprint.checkers.wordpress import WordPressChecker  # noqa: F401
from fingerprint.checkers.strava import StravaChecker  # noqa: F401
from fingerprint.checkers.mixcloud import MixcloudChecker  # noqa: F401
from fingerprint.checkers.gamejolt import GameJoltChecker  # noqa: F401
from fingerprint.checkers.discogs import DiscogsChecker  # noqa: F401
from fingerprint.checkers.bandcamp import BandcampChecker  # noqa: F401
from fingerprint.checkers.blogger import BloggerChecker  # noqa: F401
from fingerprint.checkers.itchio import ItchIOChecker  # noqa: F401
from fingerprint.checkers.somethingawful import SomethingAwfulChecker  # noqa: F401
from fingerprint.checkers.email import EmailChecker  # noqa: F401
from fingerprint.checkers.phone import PhoneChecker  # noqa: F401
from fingerprint.checkers.people import PeopleChecker  # noqa: F401
from fingerprint.checkers.address import AddressChecker  # noqa: F401
from fingerprint.checkers.domain_data import DomainDataChecker  # noqa: F401
from fingerprint.checkers.ip import IPChecker  # noqa: F401

# Email probes — per-platform account-existence checkers (email pipeline).
# Only endpoints with a live, verified registered-vs-free differential are kept;
# probes whose upstream endpoint died (gmail, github, pinterest, patreon, docker,
# strava, instagram, facebook, eventbrite, yandex) were removed 2026-11.
from fingerprint.checkers.email_probes.microsoft import MicrosoftChecker  # noqa: F401
from fingerprint.checkers.email_probes.adobe import AdobeChecker  # noqa: F401
from fingerprint.checkers.email_probes.spotify import SpotifyChecker  # noqa: F401
from fingerprint.checkers.email_probes.duolingo import DuolingoChecker  # noqa: F401
from fingerprint.checkers.email_probes.mailru import MailRuChecker  # noqa: F401
from fingerprint.checkers.email_probes.twitter import TwitterEmailChecker  # noqa: F401
from fingerprint.checkers.email_probes.lastpass import LastPassChecker  # noqa: F401
from fingerprint.checkers.email_probes.freelancer import FreelancerChecker  # noqa: F401


# Tier 2 checkers — JS-rendered, separate file, opt-in via --platforms
from fingerprint.checkers.tier2 import (  # noqa: E402
    TwitterXChecker,
    InstagramChecker,
    TikTokChecker,
    LinkedInChecker,
    FacebookChecker,
)

# Register each checker class with its platform ID
register_checker(GitHubChecker.platform_id)(GitHubChecker)
register_checker(BlueskyChecker.platform_id)(BlueskyChecker)
register_checker(RedditChecker.platform_id)(RedditChecker)
register_checker(MediumChecker.platform_id)(MediumChecker)
register_checker(DevToChecker.platform_id)(DevToChecker)
register_checker(TwitchChecker.platform_id)(TwitchChecker)
register_checker(YouTubeChecker.platform_id)(YouTubeChecker)
register_checker(SteamChecker.platform_id)(SteamChecker)
register_checker(SoundCloudChecker.platform_id)(SoundCloudChecker)
register_checker(BehanceChecker.platform_id)(BehanceChecker)
register_checker(VimeoChecker.platform_id)(VimeoChecker)
register_checker(LinktreeChecker.platform_id)(LinktreeChecker)
register_checker(CarrdChecker.platform_id)(CarrdChecker)
register_checker(DomainChecker.platform_id)(DomainChecker)
register_checker(GitLabChecker.platform_id)(GitLabChecker)
register_checker(HashnodeChecker.platform_id)(HashnodeChecker)
register_checker(SubstackChecker.platform_id)(SubstackChecker)
register_checker(DribbbleChecker.platform_id)(DribbbleChecker)
register_checker(ArtStationChecker.platform_id)(ArtStationChecker)
register_checker(DeviantArtChecker.platform_id)(DeviantArtChecker)
register_checker(GoodreadsChecker.platform_id)(GoodreadsChecker)
register_checker(LastFMChecker.platform_id)(LastFMChecker)
register_checker(TumblrChecker.platform_id)(TumblrChecker)
register_checker(FlipboardChecker.platform_id)(FlipboardChecker)
register_checker(TripAdvisorChecker.platform_id)(TripAdvisorChecker)
register_checker(PatreonChecker.platform_id)(PatreonChecker)
register_checker(PixivChecker.platform_id)(PixivChecker)
register_checker(WordPressChecker.platform_id)(WordPressChecker)
register_checker(StravaChecker.platform_id)(StravaChecker)
register_checker(MixcloudChecker.platform_id)(MixcloudChecker)
register_checker(GameJoltChecker.platform_id)(GameJoltChecker)
register_checker(DiscogsChecker.platform_id)(DiscogsChecker)
register_checker(BandcampChecker.platform_id)(BandcampChecker)
register_checker(BloggerChecker.platform_id)(BloggerChecker)
register_checker(ItchIOChecker.platform_id)(ItchIOChecker)
register_checker(SomethingAwfulChecker.platform_id)(SomethingAwfulChecker)
register_checker(EmailChecker.platform_id)(EmailChecker)
register_checker(PhoneChecker.platform_id)(PhoneChecker)
register_checker(PeopleChecker.platform_id)(PeopleChecker)
register_checker(AddressChecker.platform_id)(AddressChecker)
register_checker(DomainDataChecker.platform_id)(DomainDataChecker)
register_checker(IPChecker.platform_id)(IPChecker)
register_checker(TwitterXChecker.platform_id)(TwitterXChecker)
register_checker(InstagramChecker.platform_id)(InstagramChecker)
register_checker(TikTokChecker.platform_id)(TikTokChecker)
register_checker(LinkedInChecker.platform_id)(LinkedInChecker)
register_checker(FacebookChecker.platform_id)(FacebookChecker)

# Email probes
register_checker(MicrosoftChecker.platform_id)(MicrosoftChecker)
register_checker(AdobeChecker.platform_id)(AdobeChecker)
register_checker(SpotifyChecker.platform_id)(SpotifyChecker)
register_checker(DuolingoChecker.platform_id)(DuolingoChecker)
register_checker(MailRuChecker.platform_id)(MailRuChecker)
register_checker(TwitterEmailChecker.platform_id)(TwitterEmailChecker)
register_checker(LastPassChecker.platform_id)(LastPassChecker)
register_checker(FreelancerChecker.platform_id)(FreelancerChecker)


__all__ = [
    "AbstractBaseChecker",
    "GitHubChecker",
    "BlueskyChecker",
    "RedditChecker",
    "MediumChecker",
    "DevToChecker",
    "TwitchChecker",
    "YouTubeChecker",
    "SteamChecker",
    "SoundCloudChecker",
    "BehanceChecker",
    "VimeoChecker",
    "LinktreeChecker",
    "CarrdChecker",
    "DomainChecker",
    "GitLabChecker",
    "HashnodeChecker",
    "SubstackChecker",
    "DribbbleChecker",
    "ArtStationChecker",
    "DeviantArtChecker",
    "GoodreadsChecker",
    "LastFMChecker",
    "TumblrChecker",
    "FlipboardChecker",
    "TripAdvisorChecker",
    "PatreonChecker",
    "TwitterXChecker",
    "InstagramChecker",
    "TikTokChecker",
    "LinkedInChecker",
    "FacebookChecker",
]
