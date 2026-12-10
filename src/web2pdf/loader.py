"""Load a page in Chromium and force every lazy image to load."""

import logging
import time

from playwright.sync_api import Page, Response
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from web2pdf.resources import read_asset

log = logging.getLogger(__name__)

NETWORK_IDLE_TIMEOUT_MS = 15_000
IMAGE_TIMEOUT_S = 30


def run_script(page: Page, source: str) -> None:
    """Run a script in the page, even on a site whose Content Security Policy forbids scripts.

    Vulnerability: scripts injected into a site run with the site's cookies
    when its Content Security Policy is off.

    Countermeasure: Playwright sends this code through the DevTools protocol,
    which the policy does not cover, so the policy stays on for the page itself.
    """
    page.evaluate(f"() => {{\n{source}\n}}")


def install_helpers(page: Page) -> None:
    """Add the `__web2pdf` helper functions to the page."""
    run_script(page, read_asset("web2pdf.js"))


def open_page(page: Page, url: str) -> Response | None:
    """Open url and wait, up to a limit, for the network to go idle."""
    # Wait for the HTML only. The load event also waits for every image, and
    # one image that never responds would make the page time out.
    response = page.goto(url, wait_until="domcontentloaded")
    try:
        page.wait_for_load_state("networkidle", timeout=NETWORK_IDLE_TIMEOUT_MS)
    except PlaywrightTimeoutError:
        log.debug("network still busy after %d s, continuing", NETWORK_IDLE_TIMEOUT_MS // 1000)
    return response


def load_images(page: Page) -> None:
    """Flatten the layout and wait until every image has loaded or failed, up to a limit."""
    install_helpers(page)
    log.debug("layout changes: %s", page.evaluate("__web2pdf.flattenLayout()"))
    page.evaluate("__web2pdf.prepareImages()")
    page.evaluate("__web2pdf.scrollThrough()")
    deadline = time.monotonic() + IMAGE_TIMEOUT_S
    while (status := page.evaluate("__web2pdf.imageStatus()"))["pending"] and time.monotonic() < deadline:
        page.wait_for_timeout(250)
    for src in status["pending"]:
        log.warning("image still loading after %d s: %s", IMAGE_TIMEOUT_S, src)
    for src in status["broken"]:
        log.warning("image failed to load: %s", src)
