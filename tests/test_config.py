"""Tests for configuration module."""

from datetime import date
from pathlib import Path

import pytest

from buchhaltung.config import (
    Config,
    ConfigError,
    GmailConfig,
    OutputConfig,
    VendorRule,
    build_download_query,
    build_query,
    get_credentials_dir,
    get_credentials_path,
    get_token_path,
    load_config,
)


class TestConfigDataStructures:
    """Tests for configuration data structures."""

    def test_gmail_config_holds_label(self) -> None:
        """GmailConfig should store the Gmail label name."""
        gmail_config = GmailConfig(label="💼 Business")
        assert gmail_config.label == "💼 Business"

    def test_output_config_holds_base_dir(self) -> None:
        """OutputConfig should store the base directory path."""
        output_config = OutputConfig(base_dir=Path("/tmp/invoices"))
        assert output_config.base_dir == Path("/tmp/invoices")

    def test_config_holds_all_sections(self) -> None:
        """Config should hold gmail, output, searches, and vendor_rules."""
        config = Config(
            gmail=GmailConfig(label="💼 Test"),
            output=OutputConfig(base_dir=Path("/tmp")),
            searches=["from:test", "(invoice OR faktura)"],
            vendor_rules=[VendorRule(contains="test", vendor="Test Vendor")],
        )
        assert config.gmail.label == "💼 Test"
        assert config.output.base_dir == Path("/tmp")
        assert len(config.searches) == 2
        assert "from:test" in config.searches
        assert len(config.vendor_rules) == 1
        assert config.vendor_rules[0].vendor == "Test Vendor"

    def test_config_is_immutable(self) -> None:
        """Config should be frozen (immutable)."""
        config = Config(
            gmail=GmailConfig(label="💼 Test"),
            output=OutputConfig(base_dir=Path("/tmp")),
            searches=["from:test"],
            vendor_rules=[],
        )
        with pytest.raises(AttributeError):
            config.gmail = GmailConfig(label="Changed")  # type: ignore[misc]


class TestLoadConfig:
    """Tests for TOML configuration loading."""

    def test_load_valid_config(self, tmp_path: Path) -> None:
        """Should load a valid TOML config file."""
        config_content = """
[gmail]
label = "💼 Business"

[output]
base_dir = "/home/user/invoices"

[[searches]]
query = "from:anthropic"

[[searches]]
query = "(invoice OR faktura)"
"""
        config_path = tmp_path / "config.toml"
        config_path.write_text(config_content)

        config = load_config(config_path)

        assert config.gmail.label == "💼 Business"
        assert config.output.base_dir == Path("/home/user/invoices")
        assert len(config.searches) == 2
        assert "from:anthropic" in config.searches
        assert "(invoice OR faktura)" in config.searches

    def test_load_config_file_not_found(self, tmp_path: Path) -> None:
        """Should raise ConfigError when file doesn't exist."""
        config_path = tmp_path / "nonexistent.toml"

        with pytest.raises(ConfigError, match="Config file not found"):
            load_config(config_path)

    def test_load_config_invalid_toml(self, tmp_path: Path) -> None:
        """Should raise ConfigError for invalid TOML syntax."""
        config_path = tmp_path / "invalid.toml"
        config_path.write_text("this is not valid [ toml")

        with pytest.raises(ConfigError, match="Invalid TOML"):
            load_config(config_path)

    def test_load_config_missing_gmail_section(self, tmp_path: Path) -> None:
        """Should raise ConfigError when gmail section is missing."""
        config_content = """
[output]
base_dir = "/tmp"

[[searches]]
query = "from:test"
"""
        config_path = tmp_path / "config.toml"
        config_path.write_text(config_content)

        with pytest.raises(ConfigError, match="Missing required section.*gmail"):
            load_config(config_path)

    def test_load_config_missing_output_section(self, tmp_path: Path) -> None:
        """Should raise ConfigError when output section is missing."""
        config_content = """
[gmail]
label = "Test"

[[searches]]
query = "from:test"
"""
        config_path = tmp_path / "config.toml"
        config_path.write_text(config_content)

        with pytest.raises(ConfigError, match="Missing required section.*output"):
            load_config(config_path)

    def test_load_config_missing_label(self, tmp_path: Path) -> None:
        """Should raise ConfigError when gmail.label is missing."""
        config_content = """
[gmail]

[output]
base_dir = "/tmp"

[[searches]]
query = "from:test"
"""
        config_path = tmp_path / "config.toml"
        config_path.write_text(config_content)

        with pytest.raises(ConfigError, match="Missing required field.*gmail.label"):
            load_config(config_path)

    def test_load_config_empty_searches(self, tmp_path: Path) -> None:
        """Should allow empty searches list."""
        config_content = """
[gmail]
label = "Test"

[output]
base_dir = "/tmp"
"""
        config_path = tmp_path / "config.toml"
        config_path.write_text(config_content)

        config = load_config(config_path)
        assert config.searches == []

    def test_load_config_with_vendor_rules(self, tmp_path: Path) -> None:
        """Should parse vendor_rules from config."""
        config_content = """
[gmail]
label = "Test"

[output]
base_dir = "/tmp"

[[vendor_rules]]
contains = "@paypal"
vendor = "PayPal"

[[vendor_rules]]
contains = "inexchange"
vendor = "Avarn"
"""
        config_path = tmp_path / "config.toml"
        config_path.write_text(config_content)

        config = load_config(config_path)

        assert len(config.vendor_rules) == 2
        assert config.vendor_rules[0].contains == "@paypal"
        assert config.vendor_rules[0].vendor == "PayPal"
        assert config.vendor_rules[1].contains == "inexchange"
        assert config.vendor_rules[1].vendor == "Avarn"

    def test_load_config_empty_vendor_rules(self, tmp_path: Path) -> None:
        """Should default to empty vendor_rules list."""
        config_content = """
[gmail]
label = "Test"

[output]
base_dir = "/tmp"
"""
        config_path = tmp_path / "config.toml"
        config_path.write_text(config_content)

        config = load_config(config_path)
        assert config.vendor_rules == []

    def test_vendor_rule_is_immutable(self) -> None:
        """VendorRule should be frozen (immutable)."""
        rule = VendorRule(contains="test", vendor="Test")
        with pytest.raises(AttributeError):
            rule.vendor = "Changed"  # type: ignore[misc]


class TestXDGCredentialPaths:
    """Tests for XDG-compliant credential path resolution."""

    def test_get_credentials_dir_default(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Should use ~/.config/buchhaltung by default."""
        monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
        monkeypatch.setenv("HOME", "/home/testuser")

        creds_dir = get_credentials_dir()

        assert creds_dir == Path("/home/testuser/.config/buchhaltung")

    def test_get_credentials_dir_respects_xdg(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Should respect XDG_CONFIG_HOME when set."""
        monkeypatch.setenv("XDG_CONFIG_HOME", "/custom/config")

        creds_dir = get_credentials_dir()

        assert creds_dir == Path("/custom/config/buchhaltung")

    def test_get_credentials_path(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Should return path to credentials.json."""
        monkeypatch.setenv("XDG_CONFIG_HOME", "/custom/config")

        creds_path = get_credentials_path()

        assert creds_path == Path("/custom/config/buchhaltung/credentials.json")

    def test_get_token_path(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Should return path to token.json."""
        monkeypatch.setenv("XDG_CONFIG_HOME", "/custom/config")

        token_path = get_token_path()

        assert token_path == Path("/custom/config/buchhaltung/token.json")


class TestBuildQuery:
    """Tests for Gmail query building with auto-injection."""

    def test_build_query_appends_date_range(self) -> None:
        """Should append after: and before: to the base query."""
        result = build_query(
            base="from:anthropic",
            from_date=date(2025, 10, 1),
            to_date=date(2025, 12, 31),
            label="💼 Business",
        )

        assert "from:anthropic" in result
        assert "after:2025-10-01" in result
        assert "before:2025-12-31" in result

    def test_build_query_excludes_label(self) -> None:
        """Should append -label: to exclude already-labeled emails."""
        result = build_query(
            base="from:anthropic",
            from_date=date(2025, 10, 1),
            to_date=date(2025, 12, 31),
            label="💼 Business",
        )

        assert '-label:"💼 Business"' in result

    def test_build_query_handles_complex_base(self) -> None:
        """Should work with complex base queries."""
        result = build_query(
            base="(invoice OR faktura) has:attachment",
            from_date=date(2025, 1, 1),
            to_date=date(2025, 3, 31),
            label="Test Label",
        )

        assert "(invoice OR faktura) has:attachment" in result
        assert "after:2025-01-01" in result
        assert "before:2025-03-31" in result
        assert '-label:"Test Label"' in result

    @pytest.mark.parametrize(
        "base_query,from_date,to_date,label",
        [
            ("from:hetzner", date(2025, 1, 1), date(2025, 1, 31), "Label"),
            ("subject:invoice", date(2024, 6, 1), date(2024, 6, 30), "💼 Test"),
            ("has:attachment", date(2025, 10, 1), date(2025, 12, 31), "Business"),
        ],
    )
    def test_build_query_parametrized(
        self, base_query: str, from_date: date, to_date: date, label: str
    ) -> None:
        """Should correctly build queries for various inputs."""
        result = build_query(base_query, from_date, to_date, label)

        assert base_query in result
        assert f"after:{from_date.isoformat()}" in result
        assert f"before:{to_date.isoformat()}" in result
        assert f'-label:"{label}"' in result


class TestBuildDownloadQuery:
    """Tests for building queries to find labeled (ready to download) emails."""

    def test_build_download_query_includes_label(self) -> None:
        """Should include label: (not -label:) to find labeled emails."""
        result = build_download_query(
            from_date=date(2025, 10, 1),
            to_date=date(2025, 12, 31),
            label="💼 Business",
        )

        assert 'label:"💼 Business"' in result
        # Should NOT have the exclusion
        assert "-label:" not in result

    def test_build_download_query_includes_date_range(self) -> None:
        """Should include after: and before: for date filtering."""
        result = build_download_query(
            from_date=date(2025, 10, 1),
            to_date=date(2025, 12, 31),
            label="Test",
        )

        assert "after:2025-10-01" in result
        assert "before:2025-12-31" in result

    @pytest.mark.parametrize(
        "from_date,to_date,label",
        [
            (date(2025, 1, 1), date(2025, 3, 31), "💼 Q1"),
            (date(2024, 7, 1), date(2024, 9, 30), "Business"),
            (date(2025, 10, 1), date(2025, 12, 31), "💼 Business"),
        ],
    )
    def test_build_download_query_parametrized(
        self, from_date: date, to_date: date, label: str
    ) -> None:
        """Should correctly build download queries for various inputs."""
        result = build_download_query(from_date, to_date, label)

        assert f'label:"{label}"' in result
        assert f"after:{from_date.isoformat()}" in result
        assert f"before:{to_date.isoformat()}" in result
