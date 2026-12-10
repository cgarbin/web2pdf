"""Convert a saved Substack page in both modes and both layouts, with the network blocked.

The fixture is a server-rendered Substack post, trimmed to three figures (two
with loading="lazy"), one code block, and a teaser card. Its words, code, and
figures are placeholders, in the original markup. Each figure has a 424w and
an 848w file in its srcset.
"""

import functools
import logging
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pymupdf
import pytest
from playwright.sync_api import sync_playwright

from web2pdf.convert import convert

FIXTURE = Path(__file__).parent / "fixtures" / "substack"
FIGURES = 3
LARGEST_WIDTH = 848
LAST_SENTENCE = "Thank you for reading this sample article."
CODE_FIRST_LINE = "class TokenCounter:"
CODE_LAST_LINE = "return sum(self.step_0(t) for t in texts)"


def sample_pdf() -> bytes:
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "A PDF linked from an article")
    return doc.tobytes()


SAMPLE_PDF = sample_pdf()

PARAGRAPH = "<p>" + "Lorem ipsum dolor sit amet, consectetur adipiscing elit. " * 8 + "</p>"
# An article with active content and a local image, served with a CSP that
# allows no scripts or inline styles and enforces Trusted Types.
HOSTILE_CSP = "script-src 'none'; style-src 'self'; require-trusted-types-for 'script'"
HOSTILE_PAGE = f"""<html><head><title>Hostile</title></head><body><article><h1>Hostile</h1>
{PARAGRAPH * 6}
<img src="{(FIXTURE / "figure1-424.png").as_uri()}">
<p onmouseover="document.title = 'hacked'">Hover text.</p>
<p><a href="jav&#x09;ascript:document.title = 'hacked'">A disguised script link.</a></p>
<svg width="200" height="20"><a><animate attributeName="href" to="javascript:void 0"/>
<text x="0" y="15">An animated link.</text></a></svg>
<iframe src="http://example.invalid/"></iframe>
{PARAGRAPH * 6}
<p>The hostile page ends here.</p>
</article></body></html>""".encode()


class QuietHandler(SimpleHTTPRequestHandler):
    """Serves the fixture, plus SAMPLE_PDF at /doc.pdf, as a download when the
    URL asks for it, and HOSTILE_PAGE at /hostile.html."""

    def do_GET(self):
        if self.path == "/hostile.html":
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Security-Policy", HOSTILE_CSP)
            self.end_headers()
            self.wfile.write(HOSTILE_PAGE)
            return None
        if not self.path.startswith("/doc.pdf"):
            return super().do_GET()
        self.send_response(200)
        self.send_header("Content-Type", "application/pdf")
        self.send_header("Content-Length", str(len(SAMPLE_PDF)))
        if "attachment" in self.path:
            self.send_header("Content-Disposition", 'attachment; filename="doc.pdf"')
        self.end_headers()
        self.wfile.write(SAMPLE_PDF)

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
        browser = pw.chromium.launch(channel="chromium", chromium_sandbox=True)
        context = browser.new_context()
        context.route(
            "**/*",
            lambda route: (
                route.continue_() if route.request.url.startswith((server, "file:")) else route.abort()
            ),
        )
        yield context
        browser.close()


def pages_with(doc: pymupdf.Document, text: str) -> list[int]:
    return [i for i, page in enumerate(doc) if page.search_for(text)]


# The first two cases cover both modes and both layouts. The third loads the
# page from disk, where images cannot be downloaded over HTTP.
@pytest.mark.parametrize(
    ("mode", "layout", "scheme"),
    [("reader", "paged", "http"), ("page", "single", "http"), ("reader", "single", "file")],
)
def test_convert(context, server, tmp_path, caplog, mode, layout, scheme):
    caplog.set_level(logging.WARNING)
    base = server if scheme == "http" else FIXTURE.as_uri() + "/"
    path = convert(context, base + "index.html", tmp_path, mode=mode, layout=layout, save_html=False)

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


@pytest.mark.parametrize("query", ["", "?attachment"])
def test_pdf_url_is_saved_as_is(context, server, tmp_path, query):
    path = convert(
        context, f"{server}doc.pdf{query}", tmp_path, mode="reader", layout="single", save_html=False
    )
    assert path.read_bytes() == SAMPLE_PDF


def test_hostile_page_loses_local_files_and_active_content(context, server, tmp_path):
    path = convert(context, server + "hostile.html", tmp_path, mode="reader", layout="single", save_html=True)
    assert not any(page.get_images() for page in pymupdf.open(path))
    html = path.with_suffix(".html").read_text()
    assert "onmouseover" not in html
    assert "<iframe" not in html
    assert "<animate" not in html
    assert "ascript:" not in html


def test_hostile_page_prints_in_page_mode(context, server, tmp_path):
    path = convert(context, server + "hostile.html", tmp_path, mode="page", layout="single", save_html=False)
    assert pages_with(pymupdf.open(path), "The hostile page ends here.")
