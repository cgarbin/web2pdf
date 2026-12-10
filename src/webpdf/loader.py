"""Load a page in Chromium and force every lazy image to load."""

import logging
import time

from playwright.sync_api import Page
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from webpdf.resources import read_asset

log = logging.getLogger(__name__)

NETWORK_IDLE_TIMEOUT_MS = 15_000
IMAGE_TIMEOUT_S = 30


def install_helpers(page: Page) -> None:
    """Add the `__webpdf` helper functions to the page."""
    page.add_script_tag(content=read_asset("webpdf.js"))


def load(page: Page, url: str) -> None:
    """Open url and wait until every image has loaded, or the wait times out."""
    page.goto(url, wait_until="load")
    try:
        page.wait_for_load_state("networkidle", timeout=NETWORK_IDLE_TIMEOUT_MS)
    except PlaywrightTimeoutError:
        # Analytics and live widgets keep some pages busy indefinitely.
        log.info("network still busy after %d s, continuing", NETWORK_IDLE_TIMEOUT_MS // 1000)
    install_helpers(page)
    page.evaluate("__webpdf.prepareImages()")
    page.evaluate("__webpdf.scrollThrough()")
    _wait_for_images(page)


def _wait_for_images(page: Page) -> None:
    deadline = time.monotonic() + IMAGE_TIMEOUT_S
    while (pending := page.evaluate("__webpdf.pendingImages()")) and time.monotonic() < deadline:
        page.wait_for_timeout(250)
    for src in pending:
        log.warning("image still loading after %d s: %s", IMAGE_TIMEOUT_S, src)
    for src in page.evaluate("__webpdf.brokenImages()"):
        log.warning("image failed to load: %s", src)
