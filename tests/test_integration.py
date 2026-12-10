"""Both modes and layouts on a saved copy of a Substack page, with the network blocked.

The fixture is a server-rendered Substack post with placeholder text, trimmed to three figures
with `loading="lazy"`, one code block, and a teaser card. Each figure has a
424w and an 848w file in its srcset.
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


@pytest.mark.parametrize("layout", ["single", "paged"])
@pytest.mark.parametrize("mode", ["reader", "page"])
def test_convert(context, server, tmp_path, caplog, mode, layout):
    caplog.set_level(logging.WARNING)
    path = convert(context, server + "index.html", tmp_path, mode, layout)

    doc = pymupdf.open(path)
    text = "".join(page.get_text() for page in doc)
    images = {img[0]: img[2] for page in doc for img in page.get_images(full=True)}
    assert len(images) == FIGURES
    assert LAST_SENTENCE in text
    assert caplog.text == ""
    if layout == "single":
        assert doc.page_count == 1
    if mode == "reader":
        assert set(images.values()) == {LARGEST_WIDTH}
        assert "Subscribe" not in text
        assert "Restack" not in text
