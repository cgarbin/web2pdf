"""Files shipped in the package's assets folder."""

from functools import cache
from importlib.resources import files


@cache
def read_asset(name: str) -> str:
    """Returns the text of an asset file."""
    return (files("web2pdf") / "assets" / name).read_text(encoding="utf-8")
