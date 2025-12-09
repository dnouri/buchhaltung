"""Shared pytest fixtures for buchhaltung tests."""

from pathlib import Path

import pytest


@pytest.fixture
def sample_config_content() -> str:
    """Return a valid sample configuration TOML content."""
    return """
[gmail]
label = "💼 Business"

[output]
base_dir = "/tmp/test-invoices"

[[searches]]
query = "from:example.com subject:invoice"

[[searches]]
query = "(invoice OR faktura)"
"""


@pytest.fixture
def sample_config_file(tmp_path: Path, sample_config_content: str) -> Path:
    """Create a temporary config file and return its path."""
    config_path = tmp_path / "config.toml"
    config_path.write_text(sample_config_content)
    return config_path
