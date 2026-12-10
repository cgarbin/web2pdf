"""Convert a saved Substack page in both modes and both layouts, with the network blocked.

The fixture is a server-rendered Substack post, trimmed to three figures (two
with loading="lazy"), one code block, and a teaser card. Each figure has a 424w
and an 848w file in its srcset.
"""

import functools
import logging
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pymupdf
import pytest
from playwright.sync_api import sync_playwright

from webpdf.convert import convert

FIXTURE = Path(__file__).parent / "fixtures" / "substack"
FIGURES = 3
LARGEST_WIDTH = 848
LAST_SENTENCE = "Thank you for reading this sample article."
CODE_FIRST_LINE = "class TokenCounter:"
CODE_LAST_LINE = "return sum(self.step_0(t) for t in texts)"


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


@pytest.fixture(scope="module")
def server():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(QuietHandler, directory=FIXTURE))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_port}/"
    httpd.shutdown()


@pytest.fixture(scope="module")
def context(server):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chromium")
        context = browser.new_context(bypass_csp=True)
        context.route(
            "**/*",
            lambda route: route.continue_() if route.request.url.startswith(server) else route.abort(),
        )
        yield context
        browser.close()


def pages_with(doc: pymupdf.Document, text: str) -> list[int]:
    return [i for i, page in enumerate(doc) if page.search_for(text)]


# Two cases cover both modes and both layouts.
@pytest.mark.parametrize(("mode", "layout"), [("reader", "paged"), ("page", "single")])
def test_convert(context, server, tmp_path, caplog, mode, layout):
    caplog.set_level(logging.WARNING)
    path = convert(context, server + "index.html", tmp_path, mode=mode, layout=layout, save_html=False)

    doc = pymupdf.open(path)
    figure_pages = {}
    for i, page in enumerate(doc):
        for xref, _, width, *_ in page.get_images(full=True):
            figure_pages.setdefault(xref, set()).add(i)
            assert mode == "page" or width == LARGEST_WIDTH
    assert len(figure_pages) == FIGURES
    assert pages_with(doc, LAST_SENTENCE)
    assert caplog.text == ""
    if layout == "single":
        assert doc.page_count == 1
    else:
        assert all(len(pages) == 1 for pages in figure_pages.values())
        assert pages_with(doc, CODE_FIRST_LINE) == pages_with(doc, CODE_LAST_LINE)
    if mode == "reader":
        text = "".join(page.get_text() for page in doc)
        assert "Subscribe" not in text
        assert "Restack" not in text
