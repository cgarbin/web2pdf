"""Command-line interface: `web2pdf URL [URL ...]`."""

import argparse
import logging
import sys
from importlib.metadata import version
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

from web2pdf import browser, config
from web2pdf.convert import convert

log = logging.getLogger("web2pdf")

EPILOG = """examples:
  web2pdf 'https://example.com/post?page=2&lang=en' quote URLs that contain ? or &
  pbpaste | web2pdf -                                 URLs from the clipboard, one per line
  web2pdf --from-file reading-list.txt --layout single
  web2pdf --login https://example.com/sign-in         sign in once for later runs
"""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="web2pdf",
        description="Save web articles as PDFs with every figure, equation, and code block intact.",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("urls", nargs="*", metavar="URL", help="article URLs, or - to read them from stdin")
    parser.add_argument(
        "--from-file", metavar="FILE", help="text file with one URL per line, # for comments, - for stdin"
    )
    parser.add_argument(
        "--out",
        metavar="DIR",
        help=f'output folder. Default: ${config.ENV_OUT}, else out = "<folder>" in {config.config_file()}',
    )
    parser.add_argument(
        "--mode",
        choices=["reader", "page"],
        default="reader",
        help="reader (default): the article alone, in web2pdf's layout. "
        "page: the site's own page, for when reader mode drops content",
    )
    parser.add_argument(
        "--layout",
        choices=["single", "paged"],
        default="paged",
        help="paged (default): US Letter pages. single: one tall page, split at 200 in",
    )
    parser.add_argument(
        "--login",
        metavar="SIGN_IN_URL",
        help="open a visible browser at SIGN_IN_URL to sign in. Close the window when done. "
        "Later runs reuse the session",
    )
    parser.add_argument("--html", action="store_true", help="also save the printed HTML next to the PDF")
    parser.add_argument(
        "-v", "--verbose", action="store_true", help="show image counts, text kept, and layout details"
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {version('web2pdf')}")
    return parser


def _read_lines(parser: argparse.ArgumentParser, name: str) -> list[str]:
    try:
        text = sys.stdin.read() if name == "-" else Path(name).read_text(encoding="utf-8")
    except OSError as e:
        parser.error(f"cannot read {name}: {e.strerror}")
    # Some editors and clipboards start the text with a byte order mark.
    lines = text.removeprefix("\ufeff").splitlines()
    return [s for line in lines if (s := line.strip()) and not s.startswith("#")]


def collect_urls(parser: argparse.ArgumentParser, args: argparse.Namespace) -> list[str]:
    """Returns the URLs from the arguments, stdin, and --from-file, after checking each."""
    urls = []
    for item in args.urls:
        urls += _read_lines(parser, "-") if item == "-" else [item]
    if args.from_file:
        urls += _read_lines(parser, args.from_file)
    for url in [*urls, *([args.login] if args.login else [])]:
        if urlparse(url).scheme not in ("http", "https", "file"):
            parser.error(f"not a URL: {url} (start it with https://)")
    if not urls and not args.login:
        parser.error("give at least one URL, -, --from-file, or --login")
    return urls


class _Formatter(logging.Formatter):
    """Prefixes warnings and errors with their level."""

    def format(self, record: logging.LogRecord) -> str:
        message = super().format(record)
        return f"{record.levelname.lower()}: {message}" if record.levelno >= logging.WARNING else message


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    urls = collect_urls(parser, args)
    handler = logging.StreamHandler()
    handler.setFormatter(_Formatter("%(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.DEBUG if args.verbose else logging.INFO)

    profile = config.profile_dir()
    if not urls:
        with sync_playwright() as pw:
            browser.login(pw, profile, args.login)
        return 0
    try:
        out_dir = config.output_dir(args.out)
    except ValueError as e:
        sys.exit(f"web2pdf: error: {e}")

    failed = []
    with sync_playwright() as pw:
        if args.login:
            browser.login(pw, profile, args.login)
        context = browser.open_context(pw, profile, headless=True)
        try:
            for url in urls:
                log.info("Saving %s", url)
                try:
                    path = convert(
                        context, url, out_dir, mode=args.mode, layout=args.layout, save_html=args.html
                    )
                except Exception as e:
                    # One bad URL must not stop the rest of the batch. Only the
                    # first line is shown: Playwright appends a multi-line call log.
                    log.error(
                        "%s", (str(e).strip() or type(e).__name__).splitlines()[0], exc_info=args.verbose
                    )
                    failed.append(url)
                else:
                    print(path, flush=True)
        finally:
            context.close()
    if failed and len(urls) > 1:
        log.error("%d of %d URLs failed:\n%s", len(failed), len(urls), "\n".join(failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
