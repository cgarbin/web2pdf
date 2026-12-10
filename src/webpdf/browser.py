"""Chromium with a persistent profile so that a sign-in lasts across runs."""

import logging
from pathlib import Path

from playwright.sync_api import BrowserContext, Playwright

log = logging.getLogger(__name__)

DEFAULT_LOGIN_URL = "https://substack.com/sign-in"


def open_context(pw: Playwright, profile: Path, headless: bool = True) -> BrowserContext:
    """Launch Chromium with the given profile folder."""
    # channel="chromium" runs headless with the same full Chromium build as
    # the visible login window, which wrote the profile.
    return pw.chromium.launch_persistent_context(
        profile,
        channel="chromium",
        headless=headless,
        viewport={"width": 1280, "height": 900},
        # Pages that forbid inline scripts would block the injected helpers.
        bypass_csp=True,
    )


def login(pw: Playwright, profile: Path, url: str) -> None:
    """Open a visible browser at url and return when the user closes the window."""
    context = open_context(pw, profile, headless=False)
    page = context.pages[0] if context.pages else context.new_page()
    page.goto(url)
    log.warning("Sign in, then close the browser window to continue.")
    page.wait_for_event("close", timeout=0)
    context.close()
