"""File names for saved articles."""

import re
from datetime import date
from pathlib import Path

ALLOWED_PUNCTUATION = " ._-"
# Leaves room for the date prefix, a collision suffix, and the extension
# within the 255-byte file name limit, even for multibyte titles.
MAX_TITLE_LENGTH = 150


def sanitize(title: str) -> str:
    """Keep only letters, digits, spaces, and `. _ -` in a title."""
    kept = "".join(c if c.isalnum() or c in ALLOWED_PUNCTUATION else " " for c in title)
    # Leading dots would hide the file in Finder.
    name = re.sub(r"\s+", " ", kept).strip(" .")
    return name[:MAX_TITLE_LENGTH].rstrip(" .") or "untitled"


def pdf_stem(title: str, today: date) -> str:
    """Returns the file name without extension: `YYYY-MM-DD <title>`."""
    return f"{today:%Y-%m-%d} {sanitize(title)}"


def write_new(folder: Path, stem: str, suffix: str, data: bytes) -> Path:
    """Write data to a new file, adding ` 2`, ` 3`, ... to the stem if taken."""
    n = 1
    while True:
        path = folder / f"{stem}{f' {n}' if n > 1 else ''}{suffix}"
        try:
            # Mode "x" fails if the file exists, which makes the check and
            # the write one step.
            with path.open("xb") as f:
                f.write(data)
            return path
        except FileExistsError:
            n += 1
