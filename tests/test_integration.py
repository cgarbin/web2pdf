"""Convert a saved Substack page in both modes and both layouts, with the network blocked.

The fixture is a server-rendered Substack post, trimmed to three figures (two
with loading="lazy"), one code block, and a teaser card. Its words, code, and
figures are placeholders, in the original markup. Each figure has a 424w and
an 848w file in its srcset.
"""

import functools
import html
import logging
import re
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

# An article whose SVG figure takes its paint, transforms, and stroke scaling
# only from the site's stylesheet, through classes, a CSS variable, and
# currentColor, as chart and diagram libraries draw them. The reader page does
# not have the stylesheet.
BLUE, ORANGE, GREEN, MAGENTA, CYAN = (0, 0, 1), (1, 0.6, 0), (0, 0.5, 0), (1, 0, 1), (0, 1, 1)
RED, PURPLE, OLIVE = (1, 0, 0), (0.5, 0, 0.5), (0.5, 0.5, 0)
YELLOW, TEAL = (1, 1, 0), (0, 0.5, 0.5)
SVG_CSS = b""".figure { width: 100%; height: auto; color: rgb(0, 128, 0); --box-fill: rgb(255, 153, 0); }
.curve { fill: none; stroke: rgb(0, 0, 255); stroke-width: 3; }
.box { fill: var(--box-fill); stroke: currentColor; }
.shade { fill: url(#fade); }
.fade-start { stop-color: rgb(0, 0, 255); }
.dark-only { display: none; fill: rgb(255, 0, 255); }
.remote { fill: url(http://example.invalid/paint.svg#p) rgb(0, 255, 255); }
.halo { fill: rgb(0, 0, 0); stroke: rgb(255, 255, 255); stroke-width: 6; paint-order: stroke; }
.tilt { fill: rgb(255, 0, 0); transform: rotate(45deg); transform-box: fill-box; transform-origin: center; }
.scaled { stroke-width: 2; }
.thin { stroke: rgb(128, 0, 128); vector-effect: non-scaling-stroke; }
.thick { stroke: rgb(128, 128, 0); }
.shared-paint { fill: url(#shared); }
.inactive { visibility: hidden; }
.teal { fill: rgb(0, 128, 128); }
"""
SVG_PAGE = f"""<html><head><title>Figure</title><link rel="stylesheet" href="svg.css"></head>
<body><svg width="0" height="0"><defs><linearGradient id="shared"><stop offset="0"/></linearGradient></defs>
</svg>
<article><h1>Figure</h1>
{PARAGRAPH * 6}
<figure><svg class="figure" width="400" height="300" viewBox="0 0 400 300">
<defs><linearGradient id="fade"><stop class="fade-start" offset="0"/><stop offset="1"/></linearGradient>
</defs>
<path class="curve" d="M10 60 C 60 10, 110 110, 160 60 S 260 10, 310 60"/>
<rect class="box" x="10" y="100" width="120" height="60"/>
<rect class="shade" x="150" y="100" width="120" height="60"/>
<rect class="dark-only" x="290" y="100" width="100" height="60"/>
<rect class="remote" x="10" y="200" width="120" height="60"/>
<text class="halo" x="150" y="230">A label</text>
<rect class="tilt" x="310" y="200" width="50" height="50"/>
<g class="scaled" transform="scale(4)">
<line class="thin" x1="75" y1="5" x2="95" y2="5"/><line class="thick" x1="75" y1="10" x2="95" y2="10"/>
</g>
<rect class="shared-paint" x="150" y="250" width="100" height="40"/>
</svg><figcaption>A figure styled by the site's stylesheet.</figcaption></figure>
<figure><svg width="200" height="60"><style>.own {{ fill: rgb(255, 255, 0); }}</style>
<rect class="own" width="100" height="50"/></svg>
<figcaption>A figure with its own style sheet.</figcaption></figure>
<div class="inactive"><figure><svg width="200" height="60"><rect class="teal" width="100" height="50"/></svg>
<figcaption>A figure in a hidden tab.</figcaption></figure></div>
{PARAGRAPH * 6}
<p>The figure page ends here.</p>
</article></body></html>""".encode()
# The same article on a page whose own script breaks shadow roots, as a
# polyfill or a hostile page can.
BROKEN_SHADOW_PAGE = SVG_PAGE.replace(
    b"<head>", b"<head><script>Element.prototype.attachShadow = () => { throw new Error('no'); };</script>"
)
PAGES = {
    "/hostile.html": ("text/html", HOSTILE_PAGE, HOSTILE_CSP),
    "/svg.html": ("text/html", SVG_PAGE, None),
    "/svg.css": ("text/css", SVG_CSS, None),
    "/broken-shadow.html": ("text/html", BROKEN_SHADOW_PAGE, None),
}


class QuietHandler(SimpleHTTPRequestHandler):
    """Serves the fixture, plus SAMPLE_PDF at /doc.pdf, as a download when the
    URL asks for it, and the PAGES."""

    def do_GET(self):
        if self.path in PAGES:
            content_type, body, csp = PAGES[self.path]
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            if csp:
                self.send_header("Content-Security-Policy", csp)
            self.end_headers()
            self.wfile.write(body)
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


def same_color(a: tuple[float, ...] | None, b: tuple[float, ...]) -> bool:
    return a is not None and all(abs(x - y) < 0.01 for x, y in zip(a, b, strict=True))


def test_svg_keeps_paint_from_site_css(context, server, tmp_path):
    path = convert(context, server + "svg.html", tmp_path, mode="reader", layout="single", save_html=True)
    drawings = [d for page in pymupdf.open(path) for d in page.get_drawings()]

    def drawn(fill=None, stroke=None):
        return any(
            (fill is None or same_color(d.get("fill"), fill))
            and (stroke is None or same_color(d.get("color"), stroke))
            for d in drawings
        )

    # The curve is a stroke with no fill, not a filled black shape.
    assert any(same_color(d.get("color"), BLUE) and d.get("fill") is None for d in drawings)
    assert drawn(fill=ORANGE, stroke=GREEN)
    assert not drawn(fill=MAGENTA)
    # The remote paint is dropped for its fallback color.
    assert drawn(fill=CYAN)
    saved = html.unescape(path.with_suffix(".html").read_text())
    assert 'url("#fade")' in saved
    assert "example.invalid" not in saved
    # A label's halo paints under the text, not over it.
    assert "paint-order: stroke" in saved
    # The square turns into a diamond, which is not drawn as a rectangle.
    tilted = [d for d in drawings if same_color(d.get("fill"), RED)]
    assert tilted and tilted[0]["items"][0][0] != "re"
    # Both lines are in a group scaled 4 times, but only the thick one scales its stroke.
    thin = next(d for d in drawings if same_color(d.get("color"), PURPLE))
    thick = next(d for d in drawings if same_color(d.get("color"), OLIVE))
    assert thick["width"] == pytest.approx(4 * thin["width"], rel=0.05)
    # The figure keeps the reader layout's width, not the site's.
    assert not re.search(r'<svg[^>]*style="[^"]*(?<![-\w])width:', saved)
    # The <style> inside an SVG does not reach the article, but its paint does.
    assert drawn(fill=YELLOW)
    # A reference to a gradient outside the figure would dangle in the article.
    assert 'url("#shared")' not in saved
    # A figure in a hidden container shows, as it did before its styles were copied.
    assert drawn(fill=TEAL)


def test_svg_styles_are_skipped_when_the_page_breaks_them(context, server, tmp_path, caplog):
    caplog.set_level(logging.WARNING)
    path = convert(
        context, server + "broken-shadow.html", tmp_path, mode="reader", layout="single", save_html=False
    )
    assert pages_with(pymupdf.open(path), "The figure page ends here.")
    assert "SVG styles" in caplog.text


def test_hostile_page_prints_in_page_mode(context, server, tmp_path):
    path = convert(context, server + "hostile.html", tmp_path, mode="page", layout="single", save_html=False)
    assert pages_with(pymupdf.open(path), "The hostile page ends here.")
