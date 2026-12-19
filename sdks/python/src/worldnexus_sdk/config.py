"""Settings for the ``worldnexus`` command-line tool.

Precedence, highest first: command-line options, environment variables
(``WORLDNEXUS_API_URL``, ``WORLDNEXUS_API_KEY``, ``WORLDNEXUS_TIMEOUT``), the
config file, defaults. The config file is JSON at ``$WORLDNEXUS_CONFIG`` or
``$XDG_CONFIG_HOME/worldnexus/config.json`` (``~/.config/worldnexus/config.json``),
written with owner-only permissions because it may hold an API key.
"""

import json
import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from worldnexus_sdk._http import DEFAULT_API_URL, normalize_api_url
from worldnexus_sdk.errors import ConfigurationError

KEYS: Final = ("api-url", "api-key", "timeout")
ENV_NAMES: Final = {
    "api-url": "WORLDNEXUS_API_URL",
    "api-key": "WORLDNEXUS_API_KEY",
    "timeout": "WORLDNEXUS_TIMEOUT",
}
DEFAULT_TIMEOUT: Final = 15.0


@dataclass(frozen=True, slots=True)
class Setting:
    value: str | None
    origin: str  # "option", "environment", "config file" or "default"


def config_path(env: Mapping[str, str] | None = None) -> Path:
    source = os.environ if env is None else env
    if explicit := source.get("WORLDNEXUS_CONFIG"):
        return Path(explicit).expanduser()
    base = source.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base).expanduser() / "worldnexus" / "config.json"


def read_file(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        msg = f"cannot read config file {path}: {exc}"
        raise ConfigurationError(msg) from exc
    if not isinstance(document, dict):
        msg = f"config file {path} must hold a JSON object"
        raise ConfigurationError(msg)
    return {k: str(v) for k, v in document.items() if k in KEYS and v is not None}


def write_file(path: Path, values: Mapping[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporary = path.with_name(path.name + ".tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        json.dump(dict(sorted(values.items())), handle, indent=2)
        handle.write("\n")
    os.chmod(temporary, 0o600)
    temporary.replace(path)


def validate(key: str, value: str) -> str:
    if key not in KEYS:
        msg = f"unknown setting {key!r}; settings are {', '.join(KEYS)}"
        raise ConfigurationError(msg)
    if key == "api-url":
        return normalize_api_url(value)
    if key == "timeout":
        try:
            seconds = float(value)
        except ValueError as exc:
            raise ConfigurationError("timeout must be a number of seconds") from exc
        if not 0 < seconds <= 300:
            raise ConfigurationError("timeout must be between 0 and 300 seconds")
        return str(seconds)
    return value.strip()


def resolve(
    options: Mapping[str, str | None],
    env: Mapping[str, str] | None = None,
    path: Path | None = None,
) -> dict[str, Setting]:
    source = os.environ if env is None else env
    stored = read_file(path or config_path(source))
    defaults = {"api-url": DEFAULT_API_URL, "api-key": None, "timeout": str(DEFAULT_TIMEOUT)}
    resolved: dict[str, Setting] = {}
    for key in KEYS:
        if (value := options.get(key)) is not None:
            resolved[key] = Setting(value, "option")
        elif value := source.get(ENV_NAMES[key], "").strip():
            resolved[key] = Setting(value, "environment")
        elif key in stored:
            resolved[key] = Setting(stored[key], "config file")
        else:
            resolved[key] = Setting(defaults[key], "default")
    return resolved


def mask(secret: str | None) -> str:
    """Show an API key's public prefix only (``wnx_abc123...``)."""
    if not secret:
        return "(not set)"
    parts = secret.split("_")
    if len(parts) >= 3 and parts[0] == "wnx":
        return f"wnx_{parts[1]}_…"
    return "****"
