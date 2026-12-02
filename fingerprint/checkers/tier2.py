"""Tier 2 checkers — JS-rendered platforms.

Twitter/X: HTTP works fine for yes/no detection, og tags give fields.
Instagram, TikTok, LinkedIn, Facebook: need Playwright to render JS.
LinkedIn: reCAPTCHA will block headless browsers — document limitation.
Facebook: aggressive bot detection — try multiple URL patterns.

Requires: playwright (pip install playwright; playwright install chromium)
"""

from __future__ import annotations

import asyncio
import re
from typing import Any

from fingerprint.auth_linkedin import load_linkedin_session, has_linkedin_auth
from fingerprint.checkers.base import AbstractBaseChecker, _first_match_re
from fingerprint.models import ProfileFields, SearchResult
from fingerprint.registry import register_checker

# ---------------------------------------------------------------------------
# Shared Playwright browser — lazy, module-level singleton
# ---------------------------------------------------------------------------
_BW: Any = None
_LOCK = asyncio.Lock()
_PW: Any = None


async def _get_browser():
    """Launch Chromium on first use.

    Playwright is imported here, not at module scope: importing it spawns a driver
    transport that asyncio then complains about at interpreter shutdown ("Event loop
    is closed"), which polluted CLI and MCP stderr on every run.
    """
    global _BW
    if _BW is not None:
        return _BW
    async with _LOCK:
        if _BW is not None:
            return _BW
        global _PW
        from playwright.async_api import async_playwright
        _PW = await async_playwright().start()
        _BW = await _PW.chromium.launch(
            headless=True,
            args=[
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--disable-gpu",
                "--disable-blink-features=AutomationControlled",
            ],
        )
        return _BW


async def _new_page(timeout_s: float = 15.0):
    global _BW, _LOCK
    if _BW is None:
        _BW = await _get_browser()
        _LOCK = asyncio.Lock()
    async with _LOCK:
        if _BW is None:
            _BW = await _get_browser()
        browser = _BW
    ctx = await browser.new_context(
        user_agent=(
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/126.0.0.0 Safari/537.36"
        ),
        viewport={"width": 1280, "height": 720},
        locale="en-US",
    )
    page = await ctx.new_page()
    return page, ctx


async def shutdown_browser() -> None:
    """Close the shared Chromium and the Playwright driver.

    Without this the browser subprocess outlives asyncio's loop and every CLI run
    ends with "Exception ignored ... Event loop is closed" on stderr.
    """
    global _BW, _PW
    if _BW is not None:
        try:
            await _BW.close()
        except Exception:
            pass
        _BW = None
    if _PW is not None:
        try:
            await _PW.stop()
        except Exception:
            pass
        _PW = None


async def _close_page(page: Any, ctx: Any):
    try:
        await page.close()
    except Exception:
        pass
    try:
        await ctx.close()
    except Exception:
        pass


async def _render_session(url: str, timeout_s: float = 15.0) -> tuple[str, str, str]:
    """Session-based Playwright fallback for LinkedIn.
    Uses browser.new_context() with stored cookies/auth tokens (if any).
    If no session cookies exist, creates a clean session context and tries
    the URL anyway. Returns (html, final_url, error).
    """
    cookies = load_linkedin_session() if has_linkedin_auth() else []
    try:
        browser = await _get_browser()
    except Exception as e:
        return "", "", f"Browser init error (session): {e!r}"
    ctx = None
    page = None
    try:
        ctx = await browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/126.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1280, "height": 720},
            locale="en-US",
            cookies=cookies,
        )
        page = await ctx.new_page()
        await page.goto(url, wait_until="domcontentloaded", timeout=timeout_s * 1000)
        # Short hydration wait
        await asyncio.sleep(1.5)
        html = await page.content()
        return html, page.url, ""
    except asyncio.TimeoutError:
        html = await page.content() if page else ""
        return html, page.url if page else "", "Timeout"
    except Exception as e:
        try:
            html = await page.content() if page else ""
            return html, page.url if page else "", f"Session render error: {e!r}"
        except Exception:
            return "", url, f"Session render error: {e!r}"
    finally:
        if page is not None:
            try:
                await page.close()
            except Exception:
                pass
        if ctx is not None:
            try:
                await ctx.close()
            except Exception:
                pass


async def _render(
    url: str,
    timeout_s: float = 15.0,
    selector: str = (
        'div[data-e2e="user-avatar"], div[data-e2e="user-page"], '
        'div[data-e2e="user-title"], a[data-e2e="user-link"]'
    ),
    wait_timeout_s: float = 3.0,
) -> tuple[str, str, str]:
    """Render URL with Playwright. Returns (html, final_url, error)."""
    try:
        page, ctx = await _new_page(timeout_s)
    except Exception as e:
        return "", "", f"Browser init error: {e!r}"
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=timeout_s * 1000)
        # Give JS-rendered profile content a moment to hydrate. On real
        # profile pages, wait for a known profile-content e2e element so the
        # visible-text checks have stable signal; on 404 / anti-bot shells
        # this selector won't exist, so we fall back to a short sleep.
        try:
            await page.wait_for_selector(
                selector,
                timeout=wait_timeout_s * 1000,
            )
        except Exception:
            await asyncio.sleep(2)
        else:
            await asyncio.sleep(0.5)
        html = await page.content()
        return html, page.url, ""
    except asyncio.TimeoutError:
        html = await page.content()
        return html, page.url, "Timeout"
    except Exception as e:
        try:
            html = await page.content()
            return html, page.url, f"Render error: {e!r}"
        except Exception:
            return "", page.url if page else "", f"Render error: {e!r}"
    finally:
        await _close_page(page, ctx)


def _tiktok_visible_text(html: str) -> str:
    """Strip script/style blocks and HTML tags to get approximate visible text."""
    v = re.sub(r'<script[^>]*>.*?</script>', ' ', html, flags=re.DOTALL | re.IGNORECASE)
    v = re.sub(r'<style[^>]*>.*?</style>', ' ', v, flags=re.DOTALL | re.IGNORECASE)
    v = re.sub(r'<[^>]+>', ' ', v)
    return re.sub(r'\s+', ' ', v)


def _tiktok_extract_fields(html: str, identifier: str) -> ProfileFields:
    """Extract display_name/username/avatar from a real TikTok profile page.

    TikTok personal-pages may still serve og:tags and avatar data in some
    renders. Try them; fall back to derived values otherwise.
    """
    display_name = identifier
    username = identifier
    avatar = ""

    title_m = re.search(r'<title>([^<]+)</title>', html, re.IGNORECASE)
    title = title_m.group(1).strip() if title_m else ""

    og_title_m = re.search(
        r'<meta[^>]*property=["\']og:title["\'][^>]*content=["\']([^\'\"]+)[\"\']',
        html, re.IGNORECASE,
    )
    og_title = og_title_m.group(1).strip() if og_title_m else ""

    og_image_m = re.search(
        r'<meta[^>]*property=["\"]og:image["\'][^>]*content=["\']([^\'\"]+)[\"\']',
        html, re.IGNORECASE,
    )
    avatar = og_image_m.group(1) if og_image_m else ""

    # Prefer a real og:title if present (e.g. "Khabane lame (@khaby.lame) | TikTok").
    if og_title and og_title != title:
        m = re.match(r"^(.+?)\s*\(@(\w+)\)\s*[|]", og_title)
        if m:
            display_name = m.group(1).strip()
            username = m.group(2)
            return ProfileFields(
                display_name=display_name,
                username=username,
                avatar_url=avatar,
            )
        # og:title but no "(handle)" pattern — use it as display name.
        display_name = og_title
        username = identifier

    # Fallback: try to use the <title> if it contains the handle.
    if title and identifier in title:
        m = re.match(r"^(.+?)\s*\(@(\w+)\)\s*[|]", title)
        if m:
            display_name = m.group(1).strip()
            username = m.group(2)

    return ProfileFields(
        display_name=display_name,
        username=username,
        avatar_url=avatar,
    )


# ===================================================================
# Twitter / X — HTTP works for detection; og tags give fields
# ===================================================================

class TwitterXChecker(AbstractBaseChecker):
    platform_id = "twitter"
    platform_name = "Twitter / X"

    async def check(self, identifier: str) -> SearchResult:
        url = f"https://x.com/{identifier}"
        resp = await self._client.get_raw(url, timeout=self._timeout)
        text = resp.text

        if resp.status_code == 404 or "User Profile Not Found" in text:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                profile_url=url,
            )

        if "Just a moment" in text or "challenges.cloudflare.com" in text:
            # Cloudflare blocked HTTP — try Playwright fallback (never fabricate hits).
            html_fb, _, err_fb = await _render(url, self._timeout)
            if err_fb and ("Rejected" in err_fb or "Timeout" in err_fb or "Botwall" in err_fb):
                return SearchResult(
                    platform_id=self.platform_id,
                    platform_name=self.platform_name,
                    exists=False,
                    error=f"Cloudflare + Playwright botwall: {err_fb}",
                    profile_url=url,
                )
            # Playwright returned clean HTML (no botwall error in err_fb) — use its content.
            og_title_fb = _first_match_re(html_fb, r'<meta[^>]*property=["\']og:title["\'][^>]*content=["\']([^\'\"]+)[\"\']', )
            og_image_fb = _first_match_re(html_fb, r'<meta[^>]*property=["\']og:image["\'][^>]*content=["\']([^\'\"]+)[\"\']', )
            display_name_fb = identifier
            username_fb = identifier
            if og_title_fb:
                m_fb = re.match(r"^(.+?)\s*\(@(\w+)\)\s+", og_title_fb)
                if m_fb:
                    display_name_fb = m_fb.group(1).strip()
                    username_fb = m_fb.group(2)
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=True,
                profile_url=url,
                profile=ProfileFields(
                    display_name=display_name_fb,
                    username=username_fb,
                    avatar_url=og_image_fb,
                ),
            )

        og_title = _first_match_re(text, r'<meta[^>]*property=["\']og:title["\'][^>]*content=["\']([^\'\"]+)[\"\']', )
        og_image = _first_match_re(text, r'<meta[^>]*property=["\']og:image["\'][^>]*content=["\']([^\'\"]+)[\"\']', )

        display_name = identifier
        username = identifier
        if og_title:
            m = re.match(r"^(.+?)\s*\(@(\w+)\)\s+", og_title)
            if m:
                display_name = m.group(1).strip()
                username = m.group(2)

        return SearchResult(
            platform_id=self.platform_id,
            platform_name=self.platform_name,
            exists=True,
            profile_url=url,
            profile=ProfileFields(
                display_name=display_name,
                username=username,
                avatar_url=og_image,
            ),
        )


# ===================================================================
# Instagram — JS required
# ===================================================================

class InstagramChecker(AbstractBaseChecker):
    platform_id = "instagram"
    platform_name = "Instagram"

    async def check(self, identifier: str) -> SearchResult:
        url = f"https://www.instagram.com/{identifier}/"
        html, final_url, err = await _render(url, self._timeout)

        if err:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                error=err,
                profile_url=url,
            )

        if "Page not found" in html or "page not found" in html.lower():
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                profile_url=url,
            )

        has_ig = (
            'property="og:title"' in html
            or 'name="description"' in html
            or "instagram.com" in html
        )

        if has_ig and identifier in html:
            display_name = identifier
            og_title_m = re.search(
                r'<meta[^>]*property=["\']og:title["\'][^>]*content=["\']([^\'\"]+)[\"\']',
                html, re.IGNORECASE,
            )
            if og_title_m:
                display_name = og_title_m.group(1)

            bio_m = re.search(
                r'<meta[^>]*name=["\"]description["\'][^>]*content=["\']([^\'\"]+)[\"\']',
                html, re.IGNORECASE,
            )
            bio = bio_m.group(1) if bio_m else ""

            og_image_m = re.search(
                r'<meta[^>]*property=["\"]og:image["\'][^>]*content=["\']([^\'\"]+)[\"\']',
                html, re.IGNORECASE,
            )
            avatar = og_image_m.group(1) if og_image_m else ""

            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=True,
                profile_url=url,
                profile=ProfileFields(
                    display_name=display_name,
                    username=identifier,
                    bio=bio,
                    avatar_url=avatar,
                ),
            )

        return SearchResult(
            platform_id=self.platform_id,
            platform_name=self.platform_name,
            exists=False,
            profile_url=url,
        )


# ===================================================================
# TikTok — JS required
# ===================================================================

class TikTokChecker(AbstractBaseChecker):
    platform_id = "tiktok"
    platform_name = "TikTok"

    async def check(self, identifier: str) -> SearchResult:
        url = f"https://www.tiktok.com/@{identifier}"
        html, final_url, err = await _render(url, self._timeout)

        if err:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                error=err,
                profile_url=url,
            )

        # TikTok's anti-bot serves a degraded page to headless browsers.
        # The signal landscape (verified against real accounts khaby.lame /
        # charlidamelio / sophia and clearly-fake usernames, multiple renders
        # each) is:
        #
        # - <title> is UNRELIABLE on fakes. A real profile keeps "TikTok - Make
        #   Your Day" (or, in some renders, a real title like "Khabane lame
        #   (@khaby.lame) | TikTok"). A fake profile shows the account-not-found
        #   title MOST of the time, but NOT always — sometimes it shows the
        #   generic title instead.
        #
        # - og:title meta is MORE reliable than <title>: present on every fake
        #   render with the account-not-found message, absent on real renders
        #   (some renders still have it on real profiles though, so not fully
        #   decisive on its own).
        #
        # - Visible-text body (after stripping script/style and tags) is the
        #   most stable signal:
        #     * fake: "Couldn't find this account" appears in the visible text
        #       AND the identifier is NOT in the visible text (it's only in the
        #       raw HTML/script context, e.g. in a JS event-handler string)
        #     * real: "Couldn't find this account" is ABSENT from the visible
        #       text; the identifier IS in the visible text alongside real
        #       profile content (handle, follower counts, bio, etc.)
        #
        # Detection strategy:
        # 1. If the account-not-found phrase is in the visible text -> NOT FOUND
        #    (overrides everything else; this catches fakes even when the title
        #    and og:title are both generic).
        # 2. Else if the account-not-found phrase is in <title> or og:title
        #    -> NOT FOUND (catches the renders where the fake shows the explicit
        #    title but visible text hasn't loaded the phrase yet).
        # 3. Else if the visible text contains the identifier -> EXISTS (real
        #    profile in degraded or full mode; the identifier only appears in
        #    visible text on a real profile page in our observations).
        # 4. Else -> NOT FOUND (we couldn't confirm either way; err on the side
        #    of "not found" to avoid false positives).

        title_m = re.search(r'<title>([^<]+)</title>', html, re.IGNORECASE)
        title = title_m.group(1).strip() if title_m else ""

        og_title_m = re.search(
            r'<meta[^>]*property=["\']og:title["\'][^>]*content=["\']([^\'\"]+)[\"\']',
            html, re.IGNORECASE,
        )
        og_title = og_title_m.group(1).strip() if og_title_m else ""

        not_found_phrase = r"couldn'?t find this account"

        # 1. Visible-text check (most stable — catches fakes regardless of title).
        visible = _tiktok_visible_text(html)
        if re.search(not_found_phrase, visible, re.IGNORECASE):
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                profile_url=url,
            )

        # 2. Title-based check (catches fakes when visible text hasn't finalized).
        if (re.search(not_found_phrase, title, re.IGNORECASE)
                or re.search(not_found_phrase, og_title, re.IGNORECASE)):
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                profile_url=url,
            )

        # 3. Identifier in visible text -> real profile page.
        if identifier in visible:
            fields = _tiktok_extract_fields(html, identifier)
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=True,
                profile_url=url,
                profile=fields,
            )

        # 4. Couldn't confirm a real profile; treat as not found.
        return SearchResult(
            platform_id=self.platform_id,
            platform_name=self.platform_name,
            exists=False,
            profile_url=url,
        )


# ===================================================================
# LinkedIn — JS + reCAPTCHA, limited usefulness
# ===================================================================

class LinkedInChecker(AbstractBaseChecker):
    platform_id = "linkedin"
    platform_name = "LinkedIn"

    async def check(self, identifier: str) -> SearchResult:
        url = f"https://www.linkedin.com/in/{identifier}"
        # Approach C: clean HTTP first (requests/httpx via client.get_raw)
        try:
            resp = await self.get(url)
            text = resp.text
            status = resp.status_code
        except Exception:
            resp = await self._client.get_raw(url, timeout=self._timeout)
            text = resp.text
            status = resp.status_code

        # Clean HTTP response (200 + profile signal) -> exists
        if status == 200 and ("profile" in text.lower() or identifier in text):
            title_m = re.search(r'<title>([^<]+)</title>', text, re.IGNORECASE)
            title = title_m.group(1).strip() if title_m else identifier
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=True,
                profile_url=url,
                profile=ProfileFields(
                    display_name=title,
                    username=identifier,
                ),
            )

        # Blocked / redirect / non-200 -> fall back to Playwright (tuned)
        html, final_url, err = await _render(
            url,
            self._timeout,
            selector=".pv-top-card, h1, div.profile-topcard, div.pv-top-card",
            wait_timeout_s=10.0,
        )

        if err:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                error=f"HTTP blocked ({status}) + Playwright fallback error: {err}",
                profile_url=url,
            )

        if "reCAPTCHA" in html or "checking your browser" in html.lower() or "unusual traffic" in html.lower():
            # Approach A: try session-based Playwright fallback with stored auth cookies
            session_html, session_final_url, session_err = await _render_session(url, self._timeout)
            if session_err:
                return SearchResult(
                    platform_id=self.platform_id,
                    platform_name=self.platform_name,
                    exists=False,
                    error=(
                        "reCAPTCHA blocked — LinkedIn detected automated browser. "
                        "Session fallback also failed: " + session_err
                    ),
                    profile_url=url,
                )
            # Re-check session-rendered HTML for profile/not-found signals
            if "Page not found" in session_html or "This profile is not available" in session_html:
                return SearchResult(
                    platform_id=self.platform_id,
                    platform_name=self.platform_name,
                    exists=False,
                    profile_url=url,
                )
            if identifier in session_html:
                title_m = re.search(r'<title>([^<]+)</title>', session_html, re.IGNORECASE)
                title = title_m.group(1).strip() if title_m else identifier
                return SearchResult(
                    platform_id=self.platform_id,
                    platform_name=self.platform_name,
                    exists=True,
                    profile_url=url,
                    profile=ProfileFields(
                        display_name=title,
                        username=identifier,
                    ),
                )
            # Session rendered but no clear signal; treat as blocked with note.
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                error=(
                    "reCAPTCHA blocked — LinkedIn detected automated browser. "
                    "This checker has limited usefulness; session fallback did not yield a profile."
                ),
                profile_url=url,
            )

        if "Page not found" in html or "This profile is not available" in html:
            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=False,
                profile_url=url,
            )

        if identifier in html:
            title_m = re.search(r'<title>([^<]+)</title>', html, re.IGNORECASE)
            title = title_m.group(1).strip() if title_m else identifier

            return SearchResult(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                exists=True,
                profile_url=url,
                profile=ProfileFields(
                    display_name=title,
                    username=identifier,
                ),
            )

        return SearchResult(
            platform_id=self.platform_id,
            platform_name=self.platform_name,
            exists=False,
            profile_url=url,
        )


# ===================================================================
# Facebook — JS required, aggressive bot detection
# ===================================================================

class FacebookChecker(AbstractBaseChecker):
    platform_id = "facebook"
    platform_name = "Facebook"

    async def check(self, identifier: str) -> SearchResult:
        urls = [
            f"https://www.facebook.com/{identifier}",
            f"https://facebook.com/{identifier}",
            f"https://m.facebook.com/{identifier}",
            f"https://www.facebook.com/pages/{identifier}",
        ]

        for url in urls:
            html, final_url, err = await _render(url, self._timeout)

            if err and "Timeout" not in err:
                continue

            if "isn't available right now" in html or "This content is not available" in html:
                return SearchResult(
                    platform_id=self.platform_id,
                    platform_name=self.platform_name,
                    exists=False,
                    profile_url=url,
                )

            if "login" in final_url.lower() and "facebook" in final_url.lower():
                if identifier in html:
                    return SearchResult(
                        platform_id=self.platform_id,
                        platform_name=self.platform_name,
                        exists=True,
                        profile_url=final_url,
                        profile=ProfileFields(
                            username=identifier,
                            extra={"note": "Behind login wall — existence inferred from redirect"},
                        ),
                    )
                continue

            if "not found" in html.lower() or "404" in html:
                return SearchResult(
                    platform_id=self.platform_id,
                    platform_name=self.platform_name,
                    exists=False,
                    profile_url=url,
                )

            if identifier in html and "facebook" in html.lower():
                title_m = re.search(r'<title>([^<]+)</title>', html, re.IGNORECASE)
                title = title_m.group(1).strip() if title_m else identifier

                return SearchResult(
                    platform_id=self.platform_id,
                    platform_name=self.platform_name,
                    exists=True,
                    profile_url=url,
                    profile=ProfileFields(
                        display_name=title,
                        username=identifier,
                    ),
                )

        return SearchResult(
            platform_id=self.platform_id,
            platform_name=self.platform_name,
            exists=False,
            profile_url=f"https://www.facebook.com/{identifier}",
        )


# ---------------------------------------------------------------------------
# Registration — runs at import time so the searcher can find these checkers
# ---------------------------------------------------------------------------

register_checker(TwitterXChecker.platform_id)(TwitterXChecker)
register_checker(InstagramChecker.platform_id)(InstagramChecker)
register_checker(TikTokChecker.platform_id)(TikTokChecker)
register_checker(LinkedInChecker.platform_id)(LinkedInChecker)
register_checker(FacebookChecker.platform_id)(FacebookChecker)
