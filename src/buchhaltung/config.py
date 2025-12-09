"""Configuration loading and management."""

import os
import tomllib
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

APP_NAME = "buchhaltung"


class ConfigError(Exception):
    """Raised when configuration is invalid or cannot be loaded."""

    pass


@dataclass(frozen=True)
class VendorRule:
    """A rule for mapping email senders to vendor names."""

    contains: str  # Pattern to match (case-insensitive) in sender name/email
    vendor: str  # Vendor name to use when pattern matches


@dataclass(frozen=True)
class GmailConfig:
    """Gmail-related configuration."""

    label: str


@dataclass(frozen=True)
class OutputConfig:
    """Output directory configuration."""

    base_dir: Path


@dataclass(frozen=True)
class Config:
    """Top-level configuration container."""

    gmail: GmailConfig
    output: OutputConfig
    searches: list[str]
    vendor_rules: list[VendorRule]


def load_config(path: Path) -> Config:
    """
    Load configuration from a TOML file.

    Args:
        path: Path to the TOML configuration file.

    Returns:
        Parsed Config object.

    Raises:
        ConfigError: If the file cannot be read or is invalid.
    """
    if not path.exists():
        raise ConfigError(f"Config file not found: {path}")

    try:
        with open(path, "rb") as f:
            data = tomllib.load(f)
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"Invalid TOML syntax in {path}: {e}") from e

    return _parse_config(data)


def get_credentials_dir() -> Path:
    """
    Get the directory for storing credentials.

    Respects XDG_CONFIG_HOME, defaults to ~/.config/buchhaltung.
    """
    xdg_config_home = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg_config_home) if xdg_config_home else Path.home() / ".config"
    return base / APP_NAME


def get_credentials_path() -> Path:
    """Get the path to credentials.json."""
    return get_credentials_dir() / "credentials.json"


def get_token_path() -> Path:
    """Get the path to token.json."""
    return get_credentials_dir() / "token.json"


def build_query(base: str, from_date: date, to_date: date, label: str) -> str:
    """
    Build a Gmail search query with date range and label exclusion.

    Takes a base query and appends:
    - after:{from_date}
    - before:{to_date}
    - -label:"{label}"

    Args:
        base: The base Gmail query (e.g., "from:acme subject:invoice")
        from_date: Start date for the search
        to_date: End date for the search
        label: Label name to exclude from results

    Returns:
        Complete Gmail search query string.
    """
    parts = [
        base,
        f"after:{from_date.isoformat()}",
        f"before:{to_date.isoformat()}",
        f'-label:"{label}"',
    ]
    return " ".join(parts)


def build_download_query(from_date: date, to_date: date, label: str) -> str:
    """
    Build a Gmail search query to find labeled emails for download.

    Unlike build_query, this INCLUDES the label (not excludes it)
    because we want to download emails that have already been labeled
    as business invoices.

    Args:
        from_date: Start date for the search
        to_date: End date for the search
        label: Label name to search for

    Returns:
        Gmail search query string.
    """
    parts = [
        f'label:"{label}"',
        f"after:{from_date.isoformat()}",
        f"before:{to_date.isoformat()}",
    ]
    return " ".join(parts)


def _parse_config(data: dict[str, Any]) -> Config:
    """Parse raw TOML data into a Config object."""
    # Validate required sections
    if "gmail" not in data:
        raise ConfigError("Missing required section: [gmail]")
    if "output" not in data:
        raise ConfigError("Missing required section: [output]")

    # Parse gmail section
    gmail_data = data["gmail"]
    if "label" not in gmail_data:
        raise ConfigError("Missing required field: gmail.label")
    gmail_config = GmailConfig(label=gmail_data["label"])

    # Parse output section
    output_data = data["output"]
    if "base_dir" not in output_data:
        raise ConfigError("Missing required field: output.base_dir")
    output_config = OutputConfig(base_dir=Path(output_data["base_dir"]))

    # Parse searches (optional)
    searches: list[str] = []
    if "searches" in data:
        for search in data["searches"]:
            if "query" in search:
                searches.append(search["query"])

    # Parse vendor_rules (optional)
    vendor_rules: list[VendorRule] = []
    if "vendor_rules" in data:
        for rule_data in data["vendor_rules"]:
            vendor_rules.append(
                VendorRule(
                    contains=rule_data["contains"],
                    vendor=rule_data["vendor"],
                )
            )

    return Config(
        gmail=gmail_config,
        output=output_config,
        searches=searches,
        vendor_rules=vendor_rules,
    )
