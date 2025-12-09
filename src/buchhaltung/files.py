"""File operations: download, convert, save.

This module handles all file system operations for the buchhaltung tool:
- Quarterly folder creation and resolution
- File saving
- HTML to PDF conversion via Chromium
"""

import contextlib
import subprocess
import tempfile
from datetime import date
from pathlib import Path

# Chromium executable names to try, in order of preference
CHROMIUM_EXECUTABLES = [
    "chromium",
    "chromium-browser",
    "google-chrome",
    "google-chrome-stable",
]


def get_quarter(d: date) -> str:
    """
    Get the quarter string for a given date.

    Args:
        d: The date to get the quarter for

    Returns:
        Quarter string in format "YYYY-qN" (e.g., "2025-q4")
    """
    quarter = (d.month - 1) // 3 + 1
    return f"{d.year}-q{quarter}"


def get_quarterly_folder(base_dir: Path, d: date) -> Path:
    """
    Get the quarterly folder path for a given date, creating it if needed.

    Args:
        base_dir: Base directory for invoice storage
        d: Date to determine the quarter

    Returns:
        Path to the quarterly folder (created if it didn't exist)
    """
    quarter = get_quarter(d)
    folder = base_dir / quarter
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def save_file(content: bytes, path: Path) -> None:
    """
    Save bytes content to a file.

    Creates parent directories if needed. Overwrites existing files.

    Args:
        content: Bytes to write
        path: Destination file path
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def _find_chromium() -> str | None:
    """Find an available Chromium/Chrome executable."""
    for executable in CHROMIUM_EXECUTABLES:
        try:
            result = subprocess.run(
                [executable, "--version"],
                capture_output=True,
                timeout=5,
            )
            if result.returncode == 0:
                return executable
        except (FileNotFoundError, subprocess.TimeoutExpired):
            continue
    return None


class ConversionError(Exception):
    """Raised when HTML to PDF conversion fails."""

    pass


def convert_html_to_pdf(html_content: str, output_path: Path) -> bool:
    """
    Convert HTML content to PDF using Chromium headless mode.

    Args:
        html_content: HTML string to convert
        output_path: Where to save the resulting PDF

    Returns:
        True if conversion succeeded, False otherwise.

    Raises:
        ConversionError: If Chromium is not installed.
    """
    chromium = _find_chromium()
    if not chromium:
        raise ConversionError(
            "Chromium/Chrome not found. Please install one of:\n"
            "  - chromium\n"
            "  - chromium-browser\n"
            "  - google-chrome\n"
            "  - google-chrome-stable\n\n"
            "On Ubuntu/Debian: sudo apt install chromium-browser\n"
            "On Fedora: sudo dnf install chromium\n"
            "On macOS: brew install --cask chromium"
        )

    # Write HTML to a temporary file
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".html",
            delete=False,
            encoding="utf-8",
        ) as f:
            f.write(html_content)
            temp_html_path = Path(f.name)

        # Ensure output directory exists
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # Run Chromium to convert
        result = subprocess.run(
            [
                chromium,
                "--headless",
                "--disable-gpu",
                "--no-sandbox",
                "--disable-software-rasterizer",
                f"--print-to-pdf={output_path}",
                str(temp_html_path),
            ],
            capture_output=True,
            timeout=30,
        )

        return result.returncode == 0

    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return False

    finally:
        # Clean up temporary file
        with contextlib.suppress(NameError, OSError):
            temp_html_path.unlink()
