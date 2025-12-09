"""Tests for file operations module."""

from datetime import date
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from buchhaltung.files import (
    ConversionError,
    convert_html_to_pdf,
    get_quarter,
    get_quarterly_folder,
    save_file,
)


class TestGetQuarter:
    """Tests for quarter calculation."""

    @pytest.mark.parametrize(
        "d,expected",
        [
            # Q1: January - March
            (date(2025, 1, 1), "2025-q1"),
            (date(2025, 2, 15), "2025-q1"),
            (date(2025, 3, 31), "2025-q1"),
            # Q2: April - June
            (date(2025, 4, 1), "2025-q2"),
            (date(2025, 5, 15), "2025-q2"),
            (date(2025, 6, 30), "2025-q2"),
            # Q3: July - September
            (date(2025, 7, 1), "2025-q3"),
            (date(2025, 8, 15), "2025-q3"),
            (date(2025, 9, 30), "2025-q3"),
            # Q4: October - December
            (date(2025, 10, 1), "2025-q4"),
            (date(2025, 11, 15), "2025-q4"),
            (date(2025, 12, 31), "2025-q4"),
            # Different years
            (date(2024, 6, 15), "2024-q2"),
            (date(2023, 12, 25), "2023-q4"),
        ],
    )
    def test_get_quarter(self, d: date, expected: str) -> None:
        """Should return correct quarter string for any date."""
        assert get_quarter(d) == expected


class TestGetQuarterlyFolder:
    """Tests for quarterly folder path resolution."""

    def test_get_quarterly_folder_returns_correct_path(self, tmp_path: Path) -> None:
        """Should return path with quarter subdirectory."""
        base_dir = tmp_path / "invoices"
        result = get_quarterly_folder(base_dir, date(2025, 10, 15))

        assert result == base_dir / "2025-q4"

    def test_get_quarterly_folder_creates_directory(self, tmp_path: Path) -> None:
        """Should create the quarterly directory if it doesn't exist."""
        base_dir = tmp_path / "invoices"
        assert not base_dir.exists()

        result = get_quarterly_folder(base_dir, date(2025, 10, 15))

        assert result.exists()
        assert result.is_dir()

    def test_get_quarterly_folder_handles_existing_directory(self, tmp_path: Path) -> None:
        """Should work fine if directory already exists."""
        base_dir = tmp_path / "invoices"
        quarter_dir = base_dir / "2025-q4"
        quarter_dir.mkdir(parents=True)

        result = get_quarterly_folder(base_dir, date(2025, 10, 15))

        assert result == quarter_dir


class TestSaveFile:
    """Tests for file saving."""

    def test_save_file_writes_content(self, tmp_path: Path) -> None:
        """Should write bytes to the specified path."""
        filepath = tmp_path / "test.pdf"
        content = b"PDF content here"

        save_file(content, filepath)

        assert filepath.exists()
        assert filepath.read_bytes() == content

    def test_save_file_creates_parent_directories(self, tmp_path: Path) -> None:
        """Should create parent directories if they don't exist."""
        filepath = tmp_path / "deep" / "nested" / "path" / "test.pdf"
        content = b"PDF content"

        save_file(content, filepath)

        assert filepath.exists()
        assert filepath.read_bytes() == content

    def test_save_file_overwrites_existing(self, tmp_path: Path) -> None:
        """Should overwrite existing file."""
        filepath = tmp_path / "test.pdf"
        filepath.write_bytes(b"old content")

        save_file(b"new content", filepath)

        assert filepath.read_bytes() == b"new content"


class TestConvertHtmlToPdf:
    """Tests for HTML to PDF conversion."""

    @patch("buchhaltung.files.subprocess.run")
    def test_convert_html_to_pdf_calls_chromium(self, mock_run: MagicMock, tmp_path: Path) -> None:
        """Should call chromium with correct arguments."""
        mock_run.return_value = MagicMock(returncode=0)
        output_path = tmp_path / "output.pdf"
        html_content = "<html><body>Test</body></html>"

        result = convert_html_to_pdf(html_content, output_path)

        assert result is True
        # Called twice: once to find chromium, once to convert
        assert mock_run.call_count == 2
        # Second call is the actual conversion
        convert_call_args = mock_run.call_args_list[1][0][0]
        assert "chromium" in convert_call_args[0] or "chrome" in convert_call_args[0]
        assert "--headless" in convert_call_args
        assert any(str(output_path) in arg for arg in convert_call_args)

    @patch("buchhaltung.files.subprocess.run")
    def test_convert_html_to_pdf_returns_false_on_chromium_failure(
        self, mock_run: MagicMock, tmp_path: Path
    ) -> None:
        """Should return False when chromium process returns non-zero."""
        # First call: version check succeeds
        # Second call: conversion fails
        mock_run.side_effect = [
            MagicMock(returncode=0),  # version check
            MagicMock(returncode=1),  # conversion fails
        ]
        output_path = tmp_path / "output.pdf"

        result = convert_html_to_pdf("<html></html>", output_path)

        assert result is False

    @patch("buchhaltung.files.subprocess.run")
    def test_convert_html_to_pdf_raises_when_chromium_not_installed(
        self, mock_run: MagicMock, tmp_path: Path
    ) -> None:
        """Should raise ConversionError when chromium is not installed."""
        mock_run.side_effect = FileNotFoundError("chromium not found")
        output_path = tmp_path / "output.pdf"

        with pytest.raises(ConversionError, match="Chromium/Chrome not found"):
            convert_html_to_pdf("<html></html>", output_path)

    @patch("buchhaltung.files.subprocess.run")
    def test_convert_html_to_pdf_cleans_up_temp_file(
        self, mock_run: MagicMock, tmp_path: Path
    ) -> None:
        """Should clean up temporary HTML file after conversion."""
        mock_run.return_value = MagicMock(returncode=0)
        output_path = tmp_path / "output.pdf"

        convert_html_to_pdf("<html></html>", output_path)

        # Check no .html files left in temp directory
        # The temp file should be cleaned up
        html_files = list(tmp_path.glob("*.html"))
        assert len(html_files) == 0
