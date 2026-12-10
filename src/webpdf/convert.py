"""Convert one URL to a PDF file."""

import logging
from datetime import date
from pathlib import Path
from typing import Literal

from playwright.sync_api import BrowserContext

from webpdf import reader
from webpdf.loader import install_helpers, load
from webpdf.naming import pdf_stem, write_new
from webpdf.pdf import Layout, render_pdf

log = logging.getLogger(__name__)

type Mode = Literal["reader", "page"]


def convert(
    context: BrowserContext,
    url: str,
    out_dir: Path,
    mode: Mode = "reader",
    layout: Layout = "single",
    save_html: bool = False,
) -> Path:
    """Save url as a PDF in out_dir and return the PDF's path."""
    today = date.today()
    page = context.new_page()
    try:
        load(page, url)
        page_stats = reader.ContentStats(**page.evaluate("__webpdf.stats()"))
        log.info("%d content images in the page", page_stats.images)
        if mode == "reader":
            article = reader.extract(page)
            title = article.title
            page.close()
            page = context.new_page()
            page.set_content(reader.render_html(article, url, today), wait_until="load")
            install_helpers(page)
            article_stats = reader.ContentStats(**page.evaluate("__webpdf.stats('.webpdf-article')"))
            log.info(
                "%d content images in the article, %.0f%% of the page text",
                article_stats.images,
                100 * article_stats.text / max(page_stats.text, 1),
            )
            if warning := reader.content_check(page_stats, article_stats):
                log.warning(warning)
        else:
            title = page.title()
            removed = page.evaluate("__webpdf.removeFixed()")
            log.info("removed %d fixed and sticky elements", removed)
        pdf = render_pdf(page, layout)
        path = write_new(out_dir, pdf_stem(title, today), ".pdf", pdf)
        if save_html:
            path.with_suffix(".html").write_text(page.content(), encoding="utf-8")
        return path
    finally:
        page.close()
