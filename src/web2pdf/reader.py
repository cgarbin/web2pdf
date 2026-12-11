"""Reader mode: extract the article with Readability.js and render it in the tool's template."""

import base64
import html
import ipaddress
import logging
import mimetypes
import socket
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from string import Template
from urllib.parse import urljoin, urlparse
from urllib.request import url2pathname

from playwright.sync_api import BrowserContext, Page
from playwright.sync_api import Error as PlaywrightError

from web2pdf.loader import install_helpers, run_script
from web2pdf.resources import read_asset

log = logging.getLogger(__name__)

# Tuned on the test articles. See docs/test-results.md.
MIN_TEXT_RATIO = 0.85
DOWNLOAD_TIMEOUT_MS = 15_000
MAX_REDIRECTS = 5


@dataclass(frozen=True)
class Article:
    title: str
    byline: str | None
    published: str | None
    html: str


@dataclass(frozen=True)
class ContentStats:
    """Counts of content images and visible text characters in a page or an article."""

    images: int
    text: int


def parse_srcset(value: str) -> list[tuple[str, str]]:
    """Split a srcset into (url, descriptor) pairs, with "" for no descriptor.

    Follows the HTML parsing rules, where a URL ends at whitespace and commas
    inside a URL belong to it. Image CDN URLs often contain commas.
    """
    candidates = []
    pos, end = 0, len(value)
    while pos < end:
        while pos < end and (value[pos].isspace() or value[pos] == ","):
            pos += 1
        start = pos
        while pos < end and not value[pos].isspace():
            pos += 1
        url = value[start:pos]
        if not url:
            break
        if url.endswith(","):
            candidates.append((url.rstrip(","), ""))
            continue
        start = pos
        while pos < end and value[pos] != ",":
            pos += 1
        candidates.append((url, value[start:pos].strip()))
    return candidates


def _size_key(descriptor: str) -> tuple[int, float]:
    # A width descriptor (1456w) is the image's width in pixels. A density
    # descriptor (2x) only ranks candidates within one srcset, so any width
    # candidate ranks above any density candidate.
    try:
        if descriptor.endswith("w"):
            return (1, float(descriptor[:-1]))
        if descriptor.endswith("x"):
            return (0, float(descriptor[:-1]))
    except ValueError:
        pass
    # A candidate without a descriptor counts as 1x, as in HTML.
    return (0, 1.0)


def best_image_url(srcsets: list[str], src: str, base_url: str) -> str | None:
    """Returns the absolute URL of the largest candidate in srcsets, else of src."""
    candidates = [c for srcset in srcsets for c in parse_srcset(srcset)]
    if candidates:
        url, _ = max(candidates, key=lambda c: _size_key(c[1]))
        return urljoin(base_url, url)
    return urljoin(base_url, src) if src else None


def describe(page: ContentStats, article: ContentStats) -> str:
    """Returns `<n> of <m> images, <x> of <y> text characters (<ratio>)`."""
    ratio = article.text / page.text if page.text else 0
    return (
        f"{article.images} of {page.images} images, "
        f"{article.text:,} of {page.text:,} text characters ({ratio:.0%})"
    )


def content_check(page: ContentStats, article: ContentStats) -> str | None:
    """Returns a warning if the article has fewer images than the page or less
    than MIN_TEXT_RATIO of its text, else None."""
    if article.images >= page.images and article.text >= MIN_TEXT_RATIO * page.text:
        return None
    return f"the article kept {describe(page, article)}. Content may be missing. Try --mode page."


def extract(page: Page, page_is_local: bool) -> Article:
    """Run Readability.js on the loaded page and embed every article image."""
    page_url, work, html = page.url, page, None
    # Before the page is copied, because the copy loses the site's stylesheets.
    # The helper runs alongside the page's own scripts, which can break the
    # browser functions it uses. The article is still worth saving without it.
    try:
        log.debug("SVG styles copied: %s", page.evaluate("__web2pdf.inlineSvgStyles()"))
    except PlaywrightError as e:
        log.warning("could not copy SVG styles, so figures may lose their colors: %s", e.message)
    if page.evaluate("__web2pdf.requiresTrustedTypes()"):
        # Readability assigns HTML strings, which the page's policy blocks. It
        # runs on the serialized page in a blank page, which has no policy.
        # Serializing loses structures that only scripts can build, such as
        # nested links, so the other pages keep the live copy.
        html, work = page.content(), page.context.new_page()
        install_helpers(work)
    try:
        # run_script wraps the code in a function, which makes Readability.js's
        # top-level function local to it. The assignment makes it global again.
        run_script(work, read_asset("readability.js") + "\nwindow.Readability = Readability;")
        result = work.evaluate("([url, html]) => __web2pdf.extract(url, html)", [page_url, html])
        if result is None:
            raise RuntimeError("Readability found no article in the page. Try --mode page.")
        srcs = [_embed(page.context, img, page_url, page_is_local) for img in result["images"]]
        article_html = work.evaluate("srcs => __web2pdf.finishArticle(srcs)", srcs)
    finally:
        if work is not page:
            work.close()
    return Article(
        title=result["title"] or page.title(),
        byline=result["byline"],
        published=result["published"],
        html=article_html,
    )


def may_fetch(image_url: str, page_url: str, page_is_local: bool) -> bool:
    """Returns True if an image in the page at page_url may be read from image_url.

    Vulnerability: every image web2pdf reads is copied into the PDF. A web page
    could name a local file or a router's status page as an image and have
    web2pdf copy that private data into a PDF.

    Countermeasure: a web page may not read local files, or hosts outside the
    public internet unless the page came from such a host too. page_is_local
    says whether it did.
    """
    image, page = urlparse(image_url), urlparse(page_url)
    if image.scheme == "file":
        return page.scheme == "file"
    if image.scheme not in ("http", "https"):
        return False
    return page.scheme == "file" or page_is_local or not _resolves_locally(image.hostname)


def is_local_address(address: str) -> bool:
    """Returns True for an address outside the public internet, such as
    loopback, private, link-local, and carrier-grade NAT addresses."""
    return not ipaddress.ip_address(address).is_global


def _resolves_locally(host: str | None) -> bool:
    """Returns True if any address of host is outside the public internet.

    Vulnerability: a host can resolve to several addresses, and the download
    may connect to any of them.

    Countermeasure: one local address is enough to count the host as local.
    """
    if not host:
        return True
    try:
        addresses = {info[4][0] for info in socket.getaddrinfo(host, None)}
    except OSError:
        # A host that does not resolve cannot be downloaded from either.
        return False
    return any(is_local_address(a) for a in addresses)


def _embed(context: BrowserContext, image: dict, page_url: str, page_is_local: bool) -> str | None:
    """Returns a data URI for the image, its absolute URL if it cannot be read,
    or None to drop it from the article."""
    url = best_image_url(image["srcsets"], image["src"], page_url)
    if url is None or url.startswith("data:"):
        return url
    if not may_fetch(url, page_url, page_is_local):
        log.warning("dropping image %s: a web page may not read local files or local network hosts", url)
        return None
    if url.startswith("file:"):
        # Playwright's request client supports only HTTP, so local images are read from disk.
        image_data = _read_file(url)
    else:
        try:
            image_data = _download(context, url, page_url, page_is_local)
        except _Refused as e:
            log.warning("dropping image %s: it redirects to %s, on the local network", url, e)
            return None
    if image_data is None:
        return url
    body, content_type = image_data
    return f"data:{content_type};base64,{base64.b64encode(body).decode()}"


class _Refused(Exception):
    """A redirect led to a URL that may_fetch refuses."""


def _download(
    context: BrowserContext, url: str, page_url: str, page_is_local: bool
) -> tuple[bytes, str] | None:
    """Returns the image's bytes and content type, or None if the download fails.

    Raises _Refused if a redirect leads to a URL that may_fetch refuses.
    """
    source = url
    # Vulnerability: a public image URL that passes may_fetch can redirect to a
    # local host.
    # Countermeasure: redirects are followed one at a time, and each target
    # must pass may_fetch.
    for _ in range(MAX_REDIRECTS + 1):
        try:
            # The context's request client sends the session cookies, which
            # images on signed-in pages need. Browsers send the page as Referer
            # with image requests, and some image hosts check it.
            response = context.request.get(
                url, headers={"Referer": page_url}, timeout=DOWNLOAD_TIMEOUT_MS, max_redirects=0
            )
        except PlaywrightError as e:
            # Playwright appends a multi-line call log to its messages.
            log.warning("could not download image %s: %s", source, e.message.splitlines()[0])
            return None
        location = response.headers.get("location")
        if not (300 <= response.status < 400 and location):
            break
        url = urljoin(url, location)
        if not may_fetch(url, page_url, page_is_local):
            raise _Refused(url)
    else:
        log.warning("could not download image %s: more than %d redirects", source, MAX_REDIRECTS)
        return None
    content_type = response.headers.get("content-type", "").split(";")[0].strip()
    if not response.ok or not content_type.startswith("image/"):
        log.warning("could not download image %s: HTTP %d, %s", source, response.status, content_type)
        return None
    return response.body(), content_type


def _read_file(url: str) -> tuple[bytes, str] | None:
    """Returns the bytes and content type of a local image, or None if it cannot be read."""
    path = Path(url2pathname(urlparse(url).path))
    content_type = mimetypes.guess_type(path.name)[0] or ""
    # Vulnerability: a local page could copy a key or a document into the PDF
    # through an <img> tag.
    # Countermeasure: only files with an image type are read.
    if not content_type.startswith("image/"):
        log.warning("could not read image %s: not an image file", url)
        return None
    try:
        return path.read_bytes(), content_type
    except OSError as e:
        log.warning("could not read image %s: %s", url, e.strerror)
        return None


def _date_only(published: str) -> str:
    """Returns the date part of an ISO 8601 timestamp, or the value as given."""
    try:
        return datetime.fromisoformat(published.strip()).date().isoformat()
    except ValueError:
        return published.strip()


def render_html(article: Article, url: str, today: date) -> str:
    """Fill the HTML template with the article and its header."""
    # Vulnerability: every value comes from the page and could carry HTML or script.
    # Countermeasure: the title, byline, and URL are escaped. The article HTML
    # is inserted as is because finishArticle already removed its scripts and
    # other active content.
    meta = [f"By {article.byline}" if article.byline else None]
    if article.published:
        meta.append(f"Published {_date_only(article.published)}")
    meta.append(f"Saved {today:%Y-%m-%d}")
    meta_html = "\n".join(f"<p>{html.escape(m)}</p>" for m in meta if m)
    return Template(read_asset("template.html")).substitute(
        title=html.escape(article.title),
        url=html.escape(url),
        meta=meta_html,
        css=read_asset("reader.css"),
        content=article.html,
    )
