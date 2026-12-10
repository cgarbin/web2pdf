"""Convert one URL to a PDF file."""

import logging
from datetime import date
from pathlib import Path, PurePosixPath
from typing import Literal
from urllib.parse import urlparse

from playwright.sync_api import BrowserContext, Page
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from webpdf import reader
from webpdf.loader import install_helpers, load_images, open_page
from webpdf.naming import pdf_stem, write_new_pdf
from webpdf.pdf import Layout, render_pdf

log = logging.getLogger(__name__)

type Mode = Literal["reader", "page"]

RENDER_TIMEOUT_S = 15


def convert(
    context: BrowserContext, url: str, out_dir: Path, *, mode: Mode, layout: Layout, save_html: bool
) -> Path:
    """Save url as a PDF in out_dir and return the PDF's path."""
    today = date.today()
    page = context.new_page()
    try:
        response = open_page(page, url)
        if response and response.status >= 400:
            log.warning("the server returned HTTP %d. Saving the page anyway.", response.status)
        if response and response.headers.get("content-type", "").startswith("application/pdf"):
            # Printing would capture Chromium's PDF viewer.
            title = PurePosixPath(urlparse(page.url).path).stem
            return write_new_pdf(out_dir, pdf_stem(title, today), context.request.get(page.url).body())
        load_images(page)
        if mode == "reader":
            page_stats = reader.ContentStats(**page.evaluate("__webpdf.stats()"))
            article = reader.extract(page)
            title = article.title
            page.close()
            # A new page runs none of the site's scripts.
            page = context.new_page()
            _set_content(page, reader.render_html(article, url, today))
            install_helpers(page)
            article_stats = reader.ContentStats(**page.evaluate("__webpdf.stats('.webpdf-article')"))
            log.debug("the article kept %s", reader.describe(page_stats, article_stats))
            if warning := reader.content_check(page_stats, article_stats):
                log.warning(warning)
        else:
            title = page.title()
        path = write_new_pdf(out_dir, pdf_stem(title, today), render_pdf(page, layout))
        if save_html:
            _save_html(page, path.with_suffix(".html"))
        return path
    finally:
        page.close()


def _set_content(page: Page, html: str) -> None:
    page.set_content(html, wait_until="domcontentloaded")
    try:
        # Embedded images load at once. An image whose download failed keeps
        # its URL and may never respond.
        page.wait_for_load_state("load", timeout=RENDER_TIMEOUT_S * 1000)
    except PlaywrightTimeoutError:
        log.warning("images still loading after %d s, printing without them", RENDER_TIMEOUT_S)


def _save_html(page: Page, path: Path) -> None:
    try:
        with path.open("x", encoding="utf-8") as f:
            f.write(page.content())
    except FileExistsError:
        log.warning("not saving the HTML: %s already exists", path)
