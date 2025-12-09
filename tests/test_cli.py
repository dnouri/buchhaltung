"""Tests for CLI module."""

from datetime import UTC, date, datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from click.testing import CliRunner

from buchhaltung.cli import display_candidate, main, parse_date
from buchhaltung.gmail import EmailInfo


class TestParseDate:
    """Tests for date parsing utility."""

    def test_parse_date_valid_format(self) -> None:
        """Should parse YYYY-MM-DD format."""
        result = parse_date("2025-10-15")
        assert result == date(2025, 10, 15)

    def test_parse_date_invalid_format(self) -> None:
        """Should raise ValueError for invalid format."""
        with pytest.raises(ValueError, match="Invalid date format"):
            parse_date("15-10-2025")

    def test_parse_date_invalid_date(self) -> None:
        """Should raise ValueError for invalid date."""
        with pytest.raises(ValueError, match="Invalid date"):
            parse_date("2025-02-30")


class TestDisplayCandidate:
    """Tests for email candidate display formatting."""

    def test_display_shows_from_header_with_name_and_email(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Should display From: with sender name and email."""
        email = EmailInfo(
            id="123",
            subject="Test Invoice",
            sender_name="Acme Corp",
            sender_email="billing@acme.com",
            date=datetime(2025, 11, 25, 14, 30, tzinfo=UTC),
            has_attachments=False,
        )

        display_candidate(email, 1, 5)
        output = capsys.readouterr().out

        assert "From:" in output
        assert "Acme Corp" in output
        assert "billing@acme.com" in output

    def test_display_shows_full_date_with_time(self, capsys: pytest.CaptureFixture[str]) -> None:
        """Should display Date: with full date and time, never truncated."""
        email = EmailInfo(
            id="123",
            subject="Test",
            sender_name="Test",
            sender_email="test@test.com",
            date=datetime(2025, 11, 25, 14, 30, tzinfo=UTC),
            has_attachments=False,
        )

        display_candidate(email, 1, 5)
        output = capsys.readouterr().out

        assert "Date:" in output
        assert "2025-11-25" in output

    def test_display_shows_subject_header(self, capsys: pytest.CaptureFixture[str]) -> None:
        """Should display Subject: header."""
        email = EmailInfo(
            id="123",
            subject="Faktura 418 bifogas",
            sender_name="Test",
            sender_email="test@test.com",
            date=datetime(2025, 11, 25, 14, 30, tzinfo=UTC),
            has_attachments=False,
        )

        display_candidate(email, 1, 5)
        output = capsys.readouterr().out

        assert "Subject:" in output
        assert "Faktura 418 bifogas" in output

    def test_display_has_consistent_box_with_pipes(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Should display box with pipes on left and right sides."""
        email = EmailInfo(
            id="123",
            subject="Test",
            sender_name="Test",
            sender_email="test@test.com",
            date=datetime(2025, 11, 25, 14, 30, tzinfo=UTC),
            has_attachments=False,
        )

        display_candidate(email, 1, 5)
        output = capsys.readouterr().out

        lines = output.strip().split("\n")
        # Filter to lines that should have box characters
        box_lines = [line for line in lines if "│" in line or "╭" in line or "╰" in line]

        # Should have top border, content lines with pipes, bottom border
        assert any("╭" in line for line in box_lines), "Should have top border"
        assert any("╰" in line for line in box_lines), "Should have bottom border"
        assert any("│" in line for line in box_lines), "Should have pipe characters"

    def test_display_shows_index_and_total(self, capsys: pytest.CaptureFixture[str]) -> None:
        """Should display current index and total count."""
        email = EmailInfo(
            id="123",
            subject="Test",
            sender_name="Test",
            sender_email="test@test.com",
            date=datetime(2025, 11, 25, 14, 30, tzinfo=UTC),
            has_attachments=False,
        )

        display_candidate(email, 3, 10)
        output = capsys.readouterr().out

        assert "[3/10]" in output


class TestScanCommand:
    """Tests for the scan command."""

    @pytest.fixture
    def runner(self) -> CliRunner:
        """Create a CLI test runner."""
        return CliRunner()

    @pytest.fixture
    def sample_config(self, tmp_path: Path) -> Path:
        """Create a sample config file."""
        config_content = """
[gmail]
label = "💼 Test"

[output]
base_dir = "/tmp/invoices"

[[searches]]
query = "from:test@example.com"
"""
        config_path = tmp_path / "config.toml"
        config_path.write_text(config_content)
        return config_path

    def test_scan_requires_from_date(self, runner: CliRunner) -> None:
        """Should error when --from is not provided."""
        result = runner.invoke(main, ["scan"])
        assert result.exit_code != 0
        assert "Missing option '--from'" in result.output or "required" in result.output.lower()

    @patch("buchhaltung.cli.get_gmail_service")
    @patch("buchhaltung.cli.load_config")
    def test_scan_dry_run_shows_candidates(
        self,
        mock_load_config: MagicMock,
        mock_get_service: MagicMock,
        runner: CliRunner,
        sample_config: Path,
    ) -> None:
        """Dry run should show candidates without labeling."""
        # Setup mocks
        mock_config = MagicMock()
        mock_config.gmail.label = "💼 Test"
        mock_config.searches = ["from:test@example.com"]
        mock_load_config.return_value = mock_config

        mock_service = MagicMock()
        mock_get_service.return_value = mock_service

        # Mock search to return some candidates
        with patch("buchhaltung.cli.search_emails") as mock_search:
            mock_search.return_value = [
                EmailInfo(
                    id="msg1",
                    subject="Test Invoice",
                    sender_name="Test Sender",
                    sender_email="test@example.com",
                    date=datetime(2025, 10, 15, tzinfo=UTC),
                    has_attachments=True,
                ),
            ]

            with patch("buchhaltung.cli.get_label_id") as mock_get_label:
                mock_get_label.return_value = "Label_123"

                result = runner.invoke(
                    main,
                    ["scan", "--from", "2025-10-01", "--dry-run", "--config", str(sample_config)],
                )

        assert result.exit_code == 0
        assert "Test Invoice" in result.output or "Test Sender" in result.output
        assert "dry" in result.output.lower() or "would" in result.output.lower()

    @patch("buchhaltung.cli.get_gmail_service")
    @patch("buchhaltung.cli.load_config")
    def test_scan_no_candidates_found(
        self,
        mock_load_config: MagicMock,
        mock_get_service: MagicMock,
        runner: CliRunner,
        sample_config: Path,
    ) -> None:
        """Should show message when no candidates found."""
        mock_config = MagicMock()
        mock_config.gmail.label = "💼 Test"
        mock_config.searches = ["from:test@example.com"]
        mock_load_config.return_value = mock_config

        mock_service = MagicMock()
        mock_get_service.return_value = mock_service

        with patch("buchhaltung.cli.search_emails") as mock_search:
            mock_search.return_value = []

            with patch("buchhaltung.cli.get_label_id") as mock_get_label:
                mock_get_label.return_value = "Label_123"

                result = runner.invoke(
                    main,
                    ["scan", "--from", "2025-10-01", "--config", str(sample_config)],
                )

        assert result.exit_code == 0
        assert "no" in result.output.lower() or "0" in result.output


class TestScanInteractiveLabeling:
    """Tests for interactive labeling flow."""

    @pytest.fixture
    def runner(self) -> CliRunner:
        """Create a CLI test runner."""
        return CliRunner()

    @pytest.fixture
    def sample_config(self, tmp_path: Path) -> Path:
        """Create a sample config file."""
        config_content = """
[gmail]
label = "💼 Test"

[output]
base_dir = "/tmp/invoices"

[[searches]]
query = "from:test@example.com"
"""
        config_path = tmp_path / "config.toml"
        config_path.write_text(config_content)
        return config_path

    @patch("buchhaltung.cli.get_gmail_service")
    @patch("buchhaltung.cli.load_config")
    def test_scan_labels_on_yes(
        self,
        mock_load_config: MagicMock,
        mock_get_service: MagicMock,
        runner: CliRunner,
        sample_config: Path,
    ) -> None:
        """Should label email when user enters 'y'."""
        mock_config = MagicMock()
        mock_config.gmail.label = "💼 Test"
        mock_config.searches = ["from:test@example.com"]
        mock_load_config.return_value = mock_config

        mock_service = MagicMock()
        mock_get_service.return_value = mock_service

        with patch("buchhaltung.cli.search_emails") as mock_search:
            mock_search.return_value = [
                EmailInfo(
                    id="msg1",
                    subject="Test Invoice",
                    sender_name="Test Sender",
                    sender_email="test@example.com",
                    date=datetime(2025, 10, 15, tzinfo=UTC),
                    has_attachments=True,
                ),
            ]

            with patch("buchhaltung.cli.get_label_id") as mock_get_label:
                mock_get_label.return_value = "Label_123"

                with patch("buchhaltung.cli.add_label") as mock_add_label:
                    result = runner.invoke(
                        main,
                        ["scan", "--from", "2025-10-01", "--config", str(sample_config)],
                        input="y\n",  # User enters 'y'
                    )

                    mock_add_label.assert_called_once_with(mock_service, "msg1", "Label_123")

        assert result.exit_code == 0
        assert "Labeled" in result.output

    @patch("buchhaltung.cli.get_gmail_service")
    @patch("buchhaltung.cli.load_config")
    def test_scan_skips_on_no(
        self,
        mock_load_config: MagicMock,
        mock_get_service: MagicMock,
        runner: CliRunner,
        sample_config: Path,
    ) -> None:
        """Should skip email when user enters 'n'."""
        mock_config = MagicMock()
        mock_config.gmail.label = "💼 Test"
        mock_config.searches = ["from:test@example.com"]
        mock_load_config.return_value = mock_config

        mock_service = MagicMock()
        mock_get_service.return_value = mock_service

        with patch("buchhaltung.cli.search_emails") as mock_search:
            mock_search.return_value = [
                EmailInfo(
                    id="msg1",
                    subject="Test Invoice",
                    sender_name="Test Sender",
                    sender_email="test@example.com",
                    date=datetime(2025, 10, 15, tzinfo=UTC),
                    has_attachments=True,
                ),
            ]

            with patch("buchhaltung.cli.get_label_id") as mock_get_label:
                mock_get_label.return_value = "Label_123"

                with patch("buchhaltung.cli.add_label") as mock_add_label:
                    result = runner.invoke(
                        main,
                        ["scan", "--from", "2025-10-01", "--config", str(sample_config)],
                        input="n\n",  # User enters 'n'
                    )

                    mock_add_label.assert_not_called()

        assert result.exit_code == 0
        assert "Skipped" in result.output

    @patch("buchhaltung.cli.get_gmail_service")
    @patch("buchhaltung.cli.load_config")
    def test_scan_quits_on_q(
        self,
        mock_load_config: MagicMock,
        mock_get_service: MagicMock,
        runner: CliRunner,
        sample_config: Path,
    ) -> None:
        """Should quit early when user enters 'q'."""
        mock_config = MagicMock()
        mock_config.gmail.label = "💼 Test"
        mock_config.searches = ["from:test@example.com"]
        mock_load_config.return_value = mock_config

        mock_service = MagicMock()
        mock_get_service.return_value = mock_service

        with patch("buchhaltung.cli.search_emails") as mock_search:
            mock_search.return_value = [
                EmailInfo(
                    id="msg1",
                    subject="Invoice 1",
                    sender_name="Sender",
                    sender_email="test@example.com",
                    date=datetime(2025, 10, 15, tzinfo=UTC),
                    has_attachments=True,
                ),
                EmailInfo(
                    id="msg2",
                    subject="Invoice 2",
                    sender_name="Sender",
                    sender_email="test@example.com",
                    date=datetime(2025, 10, 16, tzinfo=UTC),
                    has_attachments=False,
                ),
            ]

            with patch("buchhaltung.cli.get_label_id") as mock_get_label:
                mock_get_label.return_value = "Label_123"

                result = runner.invoke(
                    main,
                    ["scan", "--from", "2025-10-01", "--config", str(sample_config)],
                    input="q\n",  # User quits on first email
                )

        assert result.exit_code == 0
        assert "Quit" in result.output or "quit" in result.output.lower()
        # Should only show first email
        assert "Invoice 1" in result.output


class TestDownloadCommand:
    """Tests for the download command."""

    @pytest.fixture
    def runner(self) -> CliRunner:
        """Create a CLI test runner."""
        return CliRunner()

    @pytest.fixture
    def sample_config(self, tmp_path: Path) -> Path:
        """Create a sample config file."""
        config_content = f'''
[gmail]
label = "💼 Test"

[output]
base_dir = "{tmp_path / "invoices"}"

[[searches]]
query = "from:test@example.com"
'''
        config_path = tmp_path / "config.toml"
        config_path.write_text(config_content)
        return config_path

    def test_download_requires_from_date(self, runner: CliRunner) -> None:
        """Should error when --from is not provided."""
        result = runner.invoke(main, ["download"])
        assert result.exit_code != 0
        assert "Missing option '--from'" in result.output or "required" in result.output.lower()

    @patch("buchhaltung.cli.get_gmail_service")
    @patch("buchhaltung.cli.load_config")
    def test_download_dry_run_shows_plan(
        self,
        mock_load_config: MagicMock,
        mock_get_service: MagicMock,
        runner: CliRunner,
        sample_config: Path,
        tmp_path: Path,
    ) -> None:
        """Dry run should show what would be downloaded."""
        mock_config = MagicMock()
        mock_config.gmail.label = "💼 Test"
        mock_config.output.base_dir = tmp_path / "invoices"
        mock_load_config.return_value = mock_config

        mock_service = MagicMock()
        mock_get_service.return_value = mock_service

        with patch("buchhaltung.cli.search_emails") as mock_search:
            mock_search.return_value = [
                EmailInfo(
                    id="msg1",
                    subject="Test Invoice",
                    sender_name="Anthropic",
                    sender_email="billing@anthropic.com",
                    date=datetime(2025, 10, 15, tzinfo=UTC),
                    has_attachments=True,
                ),
            ]

            with patch("buchhaltung.cli.get_label_id") as mock_get_label:
                mock_get_label.return_value = "Label_123"

                with patch("buchhaltung.cli.get_email_details") as mock_details:
                    from buchhaltung.gmail import AttachmentInfo, EmailDetails

                    mock_details.return_value = EmailDetails(
                        id="msg1",
                        subject="Test Invoice",
                        sender_name="Anthropic",
                        sender_email="billing@anthropic.com",
                        date=datetime(2025, 10, 15, tzinfo=UTC),
                        attachments=[
                            AttachmentInfo(
                                id="att1",
                                filename="Invoice-ABC12345-0001.pdf",
                                mime_type="application/pdf",
                                size=12345,
                            ),
                        ],
                        html_body=None,
                    )

                    result = runner.invoke(
                        main,
                        [
                            "download",
                            "--from",
                            "2025-10-01",
                            "--dry-run",
                            "--config",
                            str(sample_config),
                        ],
                    )

        assert result.exit_code == 0
        assert "dry" in result.output.lower() or "would" in result.output.lower()
        assert "Anthropic" in result.output

    @patch("buchhaltung.cli.get_gmail_service")
    @patch("buchhaltung.cli.load_config")
    def test_download_no_emails_found(
        self,
        mock_load_config: MagicMock,
        mock_get_service: MagicMock,
        runner: CliRunner,
        sample_config: Path,
        tmp_path: Path,
    ) -> None:
        """Should show message when no labeled emails found."""
        mock_config = MagicMock()
        mock_config.gmail.label = "💼 Test"
        mock_config.output.base_dir = tmp_path / "invoices"
        mock_load_config.return_value = mock_config

        mock_service = MagicMock()
        mock_get_service.return_value = mock_service

        with patch("buchhaltung.cli.search_emails") as mock_search:
            mock_search.return_value = []

            with patch("buchhaltung.cli.get_label_id") as mock_get_label:
                mock_get_label.return_value = "Label_123"

                result = runner.invoke(
                    main,
                    ["download", "--from", "2025-10-01", "--config", str(sample_config)],
                )

        assert result.exit_code == 0
        assert "no" in result.output.lower() or "0" in result.output


class TestScanCandidateDeduplication:
    """Tests for candidate deduplication logic."""

    def test_deduplicate_removes_duplicate_ids(self) -> None:
        """Should remove emails with same ID from multiple queries."""
        from buchhaltung.cli import deduplicate_candidates

        candidates = [
            EmailInfo(
                id="msg1",
                subject="Invoice 1",
                sender_name="Sender",
                sender_email="a@example.com",
                date=datetime(2025, 10, 15, tzinfo=UTC),
                has_attachments=True,
            ),
            EmailInfo(
                id="msg1",  # Duplicate
                subject="Invoice 1",
                sender_name="Sender",
                sender_email="a@example.com",
                date=datetime(2025, 10, 15, tzinfo=UTC),
                has_attachments=True,
            ),
            EmailInfo(
                id="msg2",
                subject="Invoice 2",
                sender_name="Sender",
                sender_email="b@example.com",
                date=datetime(2025, 10, 16, tzinfo=UTC),
                has_attachments=False,
            ),
        ]

        result = deduplicate_candidates(candidates)

        assert len(result) == 2
        assert {e.id for e in result} == {"msg1", "msg2"}

    def test_deduplicate_preserves_order(self) -> None:
        """Should preserve order of first occurrence."""
        from buchhaltung.cli import deduplicate_candidates

        candidates = [
            EmailInfo(
                id="msg1",
                subject="First",
                sender_name="A",
                sender_email="a@example.com",
                date=datetime(2025, 10, 15, tzinfo=UTC),
                has_attachments=False,
            ),
            EmailInfo(
                id="msg2",
                subject="Second",
                sender_name="B",
                sender_email="b@example.com",
                date=datetime(2025, 10, 16, tzinfo=UTC),
                has_attachments=False,
            ),
            EmailInfo(
                id="msg1",  # Duplicate of first
                subject="First Again",
                sender_name="A",
                sender_email="a@example.com",
                date=datetime(2025, 10, 15, tzinfo=UTC),
                has_attachments=False,
            ),
        ]

        result = deduplicate_candidates(candidates)

        assert len(result) == 2
        assert result[0].id == "msg1"
        assert result[1].id == "msg2"
