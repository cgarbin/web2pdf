"""Settings from the command line, the environment, and the config file."""

import os
import tomllib
from pathlib import Path

ENV_OUT = "WEBPDF_OUT"


def config_dir() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME", "~/.config")).expanduser() / "webpdf"


def profile_dir() -> Path:
    """Returns the Chromium profile folder that keeps sign-in sessions."""
    return config_dir() / "browser-profile"


def output_dir(cli_value: str | None) -> Path:
    """Returns the output folder from --out, WEBPDF_OUT, or `out` in config.toml, in that order."""
    config_file = config_dir() / "config.toml"
    value = cli_value or os.environ.get(ENV_OUT)
    if not value and config_file.exists():
        value = tomllib.loads(config_file.read_text(encoding="utf-8")).get("out")
    if not value:
        raise SystemExit(f"No output folder. Pass --out, set {ENV_OUT}, or set out in {config_file}.")
    path = Path(value).expanduser()
    # Only the last folder is created. When Google Drive is not mounted, this
    # fails and nothing is written outside Drive.
    path.mkdir(exist_ok=True)
    return path
