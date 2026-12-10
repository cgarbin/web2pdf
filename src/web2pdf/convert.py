"""Convert one URL to a PDF file."""

import logging
from datetime import date
from pathlib import Path, PurePosixPath
from typing import Literal
from urllib.parse import urlparse

from playwright.sync_api import BrowserContext, Page
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from web2pdf import reader
from web2pdf.loader import install_helpers, load_images, open_page
from web2pdf.naming import pdf_stem, write_new_pdf
from web2pdf.pdf import Layout, render_pdf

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
        try:
            response = open_page(page, url)
        except PlaywrightError as e:
            # Chromium raises this error when the server sends the URL as a file
            # download, as some servers do for PDFs.
            if "Download is starting" not in e.message:
                raise
            return _save_pdf(context, url, out_dir, today)
        if response and response.status >= 400:
            log.warning("the server returned HTTP %d. Saving the page anyway.", response.status)
        if response and response.headers.get("content-type", "").startswith("application/pdf"):
            # Chromium shows a PDF in its built-in viewer, and printing that page
            # would produce a picture of the viewer.
            return _save_pdf(context, page.url, out_dir, today)
        load_images(page)
        if mode == "reader":
            page_stats = reader.ContentStats(**page.evaluate("__web2pdf.stats()"))
            # Vulnerability: a page from a local address may embed local images
            # (see may_fetch). A site can list a private address for its own
            # name next to its public one, and a DNS check would then mark its
            # page as local.
            # Countermeasure: the check uses the address Chromium connected to.
            address = response.server_addr() if response else None
            page_is_local = bool(address) and reader.is_local_address(address["ipAddress"].strip("[]"))
            article = reader.extract(page, page_is_local)
            title = article.title
            # Links and images in the article are relative to the URL after redirects.
            final_url = page.url
            page.close()
            # A fresh page, where none of the site's scripts can change the article.
            page = context.new_page()
            _set_content(page, reader.render_html(article, final_url, today))
            install_helpers(page)
            article_stats = reader.ContentStats(**page.evaluate("__web2pdf.stats('.web2pdf-article')"))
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


def _save_pdf(context: BrowserContext, url: str, out_dir: Path, today: date) -> Path:
    """Download the PDF at url into out_dir, named after the last part of its path."""
    response = context.request.get(url)
    content_type = response.headers.get("content-type", "")
    if not response.ok or not content_type.startswith("application/pdf"):
        raise RuntimeError(f"could not download the PDF: HTTP {response.status}, {content_type or 'no type'}")
    title = PurePosixPath(urlparse(url).path).stem
    return write_new_pdf(out_dir, pdf_stem(title, today), response.body())


def _set_content(page: Page, html: str) -> None:
    page.set_content(html, wait_until="domcontentloaded")
    try:
        # Images embedded as data URIs load at once. An image that web2pdf could
        # not download still points to its URL, which may never respond.
        page.wait_for_load_state("load", timeout=RENDER_TIMEOUT_S * 1000)
    except PlaywrightTimeoutError:
        log.warning("images still loading after %d s, printing without them", RENDER_TIMEOUT_S)


def _save_html(page: Page, path: Path) -> None:
    try:
        with path.open("x", encoding="utf-8") as f:
            f.write(page.content())
    except FileExistsError:
        log.warning("not saving the HTML: %s already exists", path)
