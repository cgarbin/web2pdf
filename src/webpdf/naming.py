"""File names for saved articles."""

import re
import unicodedata
from datetime import date
from pathlib import Path

ALLOWED_PUNCTUATION = " ._-"
# Leaves room for the date prefix, a collision suffix, and the extension
# within the 255-byte file name limit of most file systems.
MAX_TITLE_BYTES = 200


def _keep(c: str) -> bool:
    # Combining marks are the accents and vowel signs of many scripts.
    return c.isalnum() or unicodedata.category(c).startswith("M") or c in ALLOWED_PUNCTUATION


def sanitize(title: str) -> str:
    """Keep only letters, digits, spaces, and `. _ -` in a title.

    Vulnerability: the title comes from the page. Slashes in it could name a
    file outside the output folder.

    Countermeasure: every slash is replaced with a space.
    """
    title = unicodedata.normalize("NFC", title)
    kept = "".join(c if _keep(c) else " " for c in title)
    name = re.sub(r"\s+", " ", kept)
    name = name.encode()[:MAX_TITLE_BYTES].decode(errors="ignore")
    # Leading dots would hide the file in Finder.
    return name.strip(" .") or "untitled"


def pdf_stem(title: str, today: date) -> str:
    """Returns the file name without extension: `<title> YYYY-MM-DD`."""
    return f"{sanitize(title)} {today:%Y-%m-%d}"


def write_new_pdf(folder: Path, stem: str, data: bytes) -> Path:
    """Write data to `<stem>.pdf`, adding ` 2`, ` 3`, ... to the stem if taken."""
    n = 1
    while True:
        path = folder / f"{stem}{f' {n}' if n > 1 else ''}.pdf"
        try:
            # Mode "x" creates the file only if no file has that name, even when
            # another run saves the same title at the same moment.
            with path.open("xb") as f:
                f.write(data)
            return path
        except FileExistsError:
            n += 1
