"""Command-line interface: `webpdf URL [URL ...]`."""

import argparse
import logging
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

from webpdf import browser, config
from webpdf.convert import convert

log = logging.getLogger("webpdf")


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="webpdf",
        description="Save web articles as PDFs with every figure and code block intact.",
    )
    parser.add_argument("urls", nargs="*", metavar="URL")
    parser.add_argument("--from-file", type=Path, metavar="FILE", help="text file with one URL per line")
    parser.add_argument(
        "--out", metavar="DIR", help=f"output folder (default: ${config.ENV_OUT} or config.toml)"
    )
    parser.add_argument("--mode", choices=["reader", "page"], default="reader")
    parser.add_argument("--layout", choices=["single", "paged"], default="single")
    parser.add_argument("--login", action="store_true", help="open a visible browser to sign in first")
    parser.add_argument("--html", action="store_true", help="also save the rendered HTML next to the PDF")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)
    if args.from_file:
        lines = args.from_file.read_text(encoding="utf-8").splitlines()
        args.urls += [line.strip() for line in lines if line.strip() and not line.startswith("#")]
    if not args.urls and not args.login:
        parser.error("give at least one URL, --from-file, or --login")
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(format="%(message)s", level=logging.INFO if args.verbose else logging.WARNING)
    out_dir = config.output_dir(args.out) if args.urls else None
    profile = config.profile_dir()
    failures = 0
    with sync_playwright() as pw:
        if args.login:
            browser.login(pw, profile, args.urls[0] if args.urls else browser.DEFAULT_LOGIN_URL)
        if not args.urls:
            return 0
        context = browser.open_context(pw, profile)
        try:
            for url in args.urls:
                log.warning("%s", url)
                try:
                    path = convert(context, url, out_dir, args.mode, args.layout, args.html)
                except Exception as e:
                    # One bad URL must not stop the rest of the batch.
                    log.error("failed: %s", e)
                    failures += 1
                else:
                    print(path)
        finally:
            context.close()
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
