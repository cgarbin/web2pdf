"""Settings from the command line, the environment, and the config file."""

import os
import tomllib
from pathlib import Path

ENV_OUT = "WEB2PDF_OUT"


def config_file() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME", "~/.config")).expanduser() / "web2pdf" / "config.toml"


def profile_dir() -> Path:
    """Returns the Chromium profile folder that keeps sign-in sessions."""
    return config_file().parent / "browser-profile"


def output_dir(cli_value: str | None) -> Path:
    """Returns the output folder from cli_value, WEB2PDF_OUT, or `out` in config.toml, in that order.

    Raises ValueError with a message for the user when no folder is set or the
    folder cannot be used.
    """
    path = config_file()
    value = cli_value or os.environ.get(ENV_OUT)
    if not value and path.exists():
        try:
            value = tomllib.loads(path.read_text(encoding="utf-8")).get("out")
        except tomllib.TOMLDecodeError as e:
            raise ValueError(f"cannot read {path}: {e}") from e
    if not value:
        raise ValueError(f'no output folder. Pass --out, set {ENV_OUT}, or add out = "<folder>" to {path}')
    out = Path(value).expanduser()
    try:
        # Only the last folder is created. A mistyped path or a drive that is
        # not mounted fails here.
        out.mkdir(exist_ok=True)
    except FileNotFoundError as e:
        raise ValueError(f"the parent folder of {out} does not exist") from e
    except FileExistsError as e:
        raise ValueError(f"{out} is a file, not a folder") from e
    return out
