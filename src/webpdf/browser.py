"""Chromium with a persistent profile so that a sign-in lasts across runs."""

import logging
from pathlib import Path

from playwright.sync_api import BrowserContext, Playwright

log = logging.getLogger(__name__)


def open_context(pw: Playwright, profile: Path, *, headless: bool) -> BrowserContext:
    """Launch Chromium with the given profile folder."""
    # channel="chromium" makes headless runs use the same Chromium build as
    # the visible login window so that a session saved at sign-in works later.
    return pw.chromium.launch_persistent_context(
        profile,
        channel="chromium",
        headless=headless,
        viewport={"width": 1280, "height": 900},
        # Vulnerability: Playwright turns Chromium's sandbox off by default. A
        # page that exploits a browser bug could then read files or start
        # programs on this computer.
        # Countermeasure: turn the sandbox on.
        chromium_sandbox=True,
    )


def login(pw: Playwright, profile: Path, url: str) -> None:
    """Open a visible browser at url and return when the user closes the window."""
    context = open_context(pw, profile, headless=False)
    page = context.pages[0] if context.pages else context.new_page()
    page.goto(url)
    log.info("Sign in, then close the browser window to continue.")
    page.wait_for_event("close", timeout=0)
    context.close()
    log.info("Session saved in %s", profile)
