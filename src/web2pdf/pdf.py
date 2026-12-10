"""Print a loaded page to PDF in the single or paged layout."""

import logging
from typing import Literal

from playwright.sync_api import Page

from web2pdf.resources import read_asset

log = logging.getLogger(__name__)

type Layout = Literal["single", "paged"]

CSS_PX_PER_INCH = 96
CONTENT_WIDTH_PX = 800
SINGLE_MARGIN_PX = 40
PAGED_MARGIN = "0.5in"
# Acrobat's maximum page size is 200 inches (14,400 points).
MAX_PAGE_HEIGHT_PX = 200 * CSS_PX_PER_INCH


def render_pdf(page: Page, layout: Layout) -> bytes:
    """Apply the print CSS and return the page as PDF bytes."""
    page.emulate_media(media="print")
    margin = PAGED_MARGIN if layout == "paged" else f"{SINGLE_MARGIN_PX}px"
    # The margins are set in CSS so that they override a site's own @page
    # rule, which would otherwise change the page count. The page has the
    # web2pdf helpers installed.
    css = f"{read_asset('print.css')}\n@page {{ margin: {margin} !important; }}"
    page.evaluate("css => __web2pdf.addStyleSheet(css)", css)
    if layout == "paged":
        return page.pdf(format="Letter", print_background=True)
    width, height = _single_page_size(page)
    return page.pdf(width=width, height=height, print_background=True)


def _single_page_size(page: Page) -> tuple[str, str]:
    # Chromium lays out the PDF at the page width minus the margins. A
    # viewport of the same width makes the measured height match the PDF.
    page.set_viewport_size({"width": CONTENT_WIDTH_PX, "height": 1000})
    height = page.evaluate("document.documentElement.scrollHeight") + 2 * SINGLE_MARGIN_PX
    if height > MAX_PAGE_HEIGHT_PX:
        log.debug(
            "content is %.0f in tall, over the %d in page limit. Splitting into pages of %d in",
            height / CSS_PX_PER_INCH,
            MAX_PAGE_HEIGHT_PX // CSS_PX_PER_INCH,
            MAX_PAGE_HEIGHT_PX // CSS_PX_PER_INCH,
        )
        height = MAX_PAGE_HEIGHT_PX
    return f"{CONTENT_WIDTH_PX + 2 * SINGLE_MARGIN_PX}px", f"{height}px"
