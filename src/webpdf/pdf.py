"""Print a loaded page to PDF in the single or paged layout."""

import logging
from typing import Literal

from playwright.sync_api import Page

from webpdf.resources import read_asset

log = logging.getLogger(__name__)

type Layout = Literal["single", "paged"]

CSS_PX_PER_INCH = 96
CONTENT_WIDTH_PX = 800
MARGIN_PX = 40
# Acrobat's maximum page size is 200 inches (14,400 points).
MAX_PAGE_HEIGHT_PX = 200 * CSS_PX_PER_INCH


def render_pdf(page: Page, layout: Layout) -> bytes:
    """Apply the print CSS and return the page as PDF bytes."""
    page.emulate_media(media="print")
    page.add_style_tag(content=read_asset("print.css"))
    if layout == "paged":
        margin = "0.5in"
        return page.pdf(
            format="Letter",
            margin={"top": margin, "bottom": margin, "left": margin, "right": margin},
            print_background=True,
        )
    return _single_page(page)


def _single_page(page: Page) -> bytes:
    # Chromium lays out the PDF at the page width minus the margins. A
    # viewport of the same width makes the measured height match the PDF.
    page.set_viewport_size({"width": CONTENT_WIDTH_PX, "height": 1000})
    content_height = page.evaluate("document.documentElement.scrollHeight")
    height = content_height + 2 * MARGIN_PX
    if height > MAX_PAGE_HEIGHT_PX:
        log.warning(
            "content is %.0f in tall, over the %d in page limit. Splitting into pages of %d in",
            height / CSS_PX_PER_INCH,
            MAX_PAGE_HEIGHT_PX // CSS_PX_PER_INCH,
            MAX_PAGE_HEIGHT_PX // CSS_PX_PER_INCH,
        )
        height = MAX_PAGE_HEIGHT_PX
    margin = f"{MARGIN_PX}px"
    return page.pdf(
        width=f"{CONTENT_WIDTH_PX + 2 * MARGIN_PX}px",
        height=f"{height}px",
        margin={"top": margin, "bottom": margin, "left": margin, "right": margin},
        print_background=True,
    )
