"""Tests for Gmail operations module."""

from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from buchhaltung.gmail import (
    AttachmentInfo,
    EmailDetails,
    EmailInfo,
    GmailError,
    add_label,
    download_attachment,
    get_email_details,
    get_gmail_service,
    get_label_id,
    search_emails,
)


class TestDataStructures:
    """Tests for Gmail data structures."""

    def test_email_info_holds_basic_data(self) -> None:
        """EmailInfo should store basic email metadata."""
        email = EmailInfo(
            id="msg123",
            subject="Your invoice",
            sender_name="Anthropic",
            sender_email="billing@anthropic.com",
            date=datetime(2025, 10, 15, 12, 0, 0, tzinfo=UTC),
            has_attachments=True,
        )
        assert email.id == "msg123"
        assert email.subject == "Your invoice"
        assert email.sender_name == "Anthropic"
        assert email.sender_email == "billing@anthropic.com"
        assert email.has_attachments is True

    def test_attachment_info_holds_attachment_data(self) -> None:
        """AttachmentInfo should store attachment metadata."""
        attachment = AttachmentInfo(
            id="att456",
            filename="invoice.pdf",
            mime_type="application/pdf",
            size=12345,
        )
        assert attachment.id == "att456"
        assert attachment.filename == "invoice.pdf"
        assert attachment.mime_type == "application/pdf"
        assert attachment.size == 12345

    def test_email_details_holds_full_data(self) -> None:
        """EmailDetails should store complete email data."""
        details = EmailDetails(
            id="msg123",
            subject="Your invoice",
            sender_name="Anthropic",
            sender_email="billing@anthropic.com",
            date=datetime(2025, 10, 15, 12, 0, 0, tzinfo=UTC),
            attachments=[
                AttachmentInfo(
                    id="att1", filename="invoice.pdf", mime_type="application/pdf", size=1000
                )
            ],
            html_body="<html><body>Invoice</body></html>",
        )
        assert details.id == "msg123"
        assert len(details.attachments) == 1
        assert details.attachments[0].filename == "invoice.pdf"
        assert details.html_body == "<html><body>Invoice</body></html>"

    def test_email_details_html_body_can_be_none(self) -> None:
        """EmailDetails should allow None for html_body."""
        details = EmailDetails(
            id="msg123",
            subject="Plain text email",
            sender_name="Test",
            sender_email="test@example.com",
            date=datetime(2025, 10, 15, tzinfo=UTC),
            attachments=[],
            html_body=None,
        )
        assert details.html_body is None


class TestAuthentication:
    """Tests for Gmail authentication."""

    def test_get_gmail_service_raises_when_no_credentials(self, tmp_path: Path) -> None:
        """Should raise GmailError when credentials.json doesn't exist."""
        creds_path = tmp_path / "credentials.json"
        token_path = tmp_path / "token.json"

        with pytest.raises(GmailError, match="credentials.json not found"):
            get_gmail_service(creds_path, token_path)

    @patch("buchhaltung.gmail.build")
    @patch("buchhaltung.gmail.Credentials")
    def test_get_gmail_service_uses_existing_token(
        self, mock_credentials_class: MagicMock, mock_build: MagicMock, tmp_path: Path
    ) -> None:
        """Should use existing valid token without re-authenticating."""
        creds_path = tmp_path / "credentials.json"
        creds_path.write_text('{"installed": {}}')
        token_path = tmp_path / "token.json"
        token_path.write_text('{"token": "test"}')

        # Mock valid credentials
        mock_creds = MagicMock()
        mock_creds.valid = True
        mock_credentials_class.from_authorized_user_file.return_value = mock_creds

        mock_service = MagicMock()
        mock_build.return_value = mock_service

        service = get_gmail_service(creds_path, token_path)

        assert service == mock_service
        mock_credentials_class.from_authorized_user_file.assert_called_once()
        mock_build.assert_called_once_with("gmail", "v1", credentials=mock_creds)

    @patch("buchhaltung.gmail.build")
    @patch("buchhaltung.gmail.Request")
    @patch("buchhaltung.gmail.Credentials")
    def test_get_gmail_service_refreshes_expired_token(
        self,
        mock_credentials_class: MagicMock,
        mock_request: MagicMock,
        mock_build: MagicMock,
        tmp_path: Path,
    ) -> None:
        """Should refresh expired token if refresh_token is available."""
        creds_path = tmp_path / "credentials.json"
        creds_path.write_text('{"installed": {}}')
        token_path = tmp_path / "token.json"
        token_path.write_text('{"token": "test"}')

        # Mock expired but refreshable credentials
        mock_creds = MagicMock()
        mock_creds.valid = False
        mock_creds.expired = True
        mock_creds.refresh_token = "refresh_token_value"
        mock_creds.to_json.return_value = '{"refreshed": "token"}'
        mock_credentials_class.from_authorized_user_file.return_value = mock_creds

        mock_service = MagicMock()
        mock_build.return_value = mock_service

        service = get_gmail_service(creds_path, token_path)

        assert service == mock_service
        mock_creds.refresh.assert_called_once()


class TestSearchEmails:
    """Tests for email search functionality."""

    def test_search_emails_returns_email_info_list(self) -> None:
        """Should return list of EmailInfo from search results."""
        mock_service = MagicMock()

        # Mock the Gmail API response
        mock_service.users().messages().list().execute.return_value = {
            "messages": [{"id": "msg1"}, {"id": "msg2"}],
        }

        # Mock getting message details
        def get_message(userId: str, id: str, format: str, metadataHeaders: list[str]) -> MagicMock:
            mock = MagicMock()
            if id == "msg1":
                mock.execute.return_value = {
                    "id": "msg1",
                    "payload": {
                        "headers": [
                            {"name": "From", "value": "Anthropic <billing@anthropic.com>"},
                            {"name": "Subject", "value": "Your invoice"},
                            {"name": "Date", "value": "Mon, 15 Oct 2025 12:00:00 +0000"},
                        ],
                        "parts": [{"filename": "invoice.pdf", "body": {"attachmentId": "att1"}}],
                    },
                }
            else:
                mock.execute.return_value = {
                    "id": "msg2",
                    "payload": {
                        "headers": [
                            {"name": "From", "value": "noreply@hetzner.com"},
                            {"name": "Subject", "value": "Hetzner Invoice"},
                            {"name": "Date", "value": "Tue, 16 Oct 2025 10:00:00 +0000"},
                        ],
                    },
                }
            return mock

        mock_service.users().messages().get.side_effect = get_message

        emails = search_emails(mock_service, "test query", max_results=10)

        assert len(emails) == 2
        assert emails[0].id == "msg1"
        assert emails[0].sender_name == "Anthropic"
        assert emails[0].sender_email == "billing@anthropic.com"
        assert emails[0].subject == "Your invoice"
        assert emails[0].has_attachments is True

        assert emails[1].id == "msg2"
        assert emails[1].sender_email == "noreply@hetzner.com"
        assert emails[1].has_attachments is False

    def test_search_emails_handles_empty_results(self) -> None:
        """Should return empty list when no messages found."""
        mock_service = MagicMock()
        mock_service.users().messages().list().execute.return_value = {}

        emails = search_emails(mock_service, "query with no results")

        assert emails == []

    def test_search_emails_handles_pagination(self) -> None:
        """Should fetch all pages of results."""
        mock_service = MagicMock()

        # First page with nextPageToken
        first_response = {
            "messages": [{"id": "msg1"}],
            "nextPageToken": "token123",
        }
        # Second page without nextPageToken
        second_response = {
            "messages": [{"id": "msg2"}],
        }

        mock_list = MagicMock()
        mock_list.execute.side_effect = [first_response, second_response]
        mock_service.users().messages().list.return_value = mock_list

        # Mock message details
        mock_get = MagicMock()
        mock_get.execute.return_value = {
            "id": "msg",
            "payload": {
                "headers": [
                    {"name": "From", "value": "test@example.com"},
                    {"name": "Subject", "value": "Test"},
                    {"name": "Date", "value": "Mon, 15 Oct 2025 12:00:00 +0000"},
                ],
            },
        }
        mock_service.users().messages().get.return_value = mock_get

        emails = search_emails(mock_service, "test", max_results=100)

        assert len(emails) == 2
        # Verify list was called twice (pagination)
        assert mock_service.users().messages().list.call_count == 2


class TestGetEmailDetails:
    """Tests for fetching full email details."""

    def test_get_email_details_with_attachments(self) -> None:
        """Should parse email with PDF attachments."""
        mock_service = MagicMock()
        mock_service.users().messages().get().execute.return_value = {
            "id": "msg123",
            "payload": {
                "headers": [
                    {"name": "From", "value": "Anthropic <billing@anthropic.com>"},
                    {"name": "Subject", "value": "Your invoice #12345"},
                    {"name": "Date", "value": "Mon, 15 Oct 2025 12:00:00 +0000"},
                ],
                "parts": [
                    {
                        "mimeType": "text/html",
                        "body": {"data": "PGh0bWw+Qm9keTwvaHRtbD4="},  # base64: <html>Body</html>
                    },
                    {
                        "filename": "invoice.pdf",
                        "mimeType": "application/pdf",
                        "body": {"attachmentId": "att1", "size": 12345},
                    },
                ],
            },
        }

        details = get_email_details(mock_service, "msg123")

        assert details.id == "msg123"
        assert details.subject == "Your invoice #12345"
        assert details.sender_email == "billing@anthropic.com"
        assert len(details.attachments) == 1
        assert details.attachments[0].filename == "invoice.pdf"
        assert details.attachments[0].id == "att1"
        assert details.attachments[0].size == 12345
        assert details.html_body == "<html>Body</html>"

    def test_get_email_details_without_attachments(self) -> None:
        """Should handle email without attachments."""
        mock_service = MagicMock()
        mock_service.users().messages().get().execute.return_value = {
            "id": "msg456",
            "payload": {
                "headers": [
                    {"name": "From", "value": "Apple <no-reply@apple.com>"},
                    {"name": "Subject", "value": "Your receipt"},
                    {"name": "Date", "value": "Tue, 16 Oct 2025 10:00:00 +0000"},
                ],
                "mimeType": "text/html",
                "body": {"data": "PGh0bWw+UmVjZWlwdDwvaHRtbD4="},  # <html>Receipt</html>
            },
        }

        details = get_email_details(mock_service, "msg456")

        assert details.id == "msg456"
        assert details.sender_name == "Apple"
        assert len(details.attachments) == 0
        assert details.html_body == "<html>Receipt</html>"

    def test_get_email_details_nested_parts(self) -> None:
        """Should find attachments in nested MIME parts."""
        mock_service = MagicMock()
        mock_service.users().messages().get().execute.return_value = {
            "id": "msg789",
            "payload": {
                "headers": [
                    {"name": "From", "value": "test@example.com"},
                    {"name": "Subject", "value": "Nested email"},
                    {"name": "Date", "value": "Wed, 17 Oct 2025 08:00:00 +0000"},
                ],
                "parts": [
                    {
                        "mimeType": "multipart/alternative",
                        "parts": [
                            {"mimeType": "text/plain", "body": {"data": "dGV4dA=="}},
                            {"mimeType": "text/html", "body": {"data": "PGh0bWw+PC9odG1sPg=="}},
                        ],
                    },
                    {
                        "filename": "document.pdf",
                        "mimeType": "application/pdf",
                        "body": {"attachmentId": "att2", "size": 5000},
                    },
                ],
            },
        }

        details = get_email_details(mock_service, "msg789")

        assert len(details.attachments) == 1
        assert details.attachments[0].filename == "document.pdf"
        assert details.html_body == "<html></html>"


class TestLabelOperations:
    """Tests for Gmail label operations."""

    def test_get_label_id_finds_label(self) -> None:
        """Should return label ID when label exists."""
        mock_service = MagicMock()
        mock_service.users().labels().list().execute.return_value = {
            "labels": [
                {"id": "Label_123", "name": "💼 Business"},
                {"id": "Label_456", "name": "Other Label"},
            ]
        }

        label_id = get_label_id(mock_service, "💼 Business")

        assert label_id == "Label_123"

    def test_get_label_id_returns_none_when_not_found(self) -> None:
        """Should return None when label doesn't exist."""
        mock_service = MagicMock()
        mock_service.users().labels().list().execute.return_value = {
            "labels": [
                {"id": "Label_123", "name": "Some Label"},
            ]
        }

        label_id = get_label_id(mock_service, "Nonexistent Label")

        assert label_id is None

    def test_add_label_calls_modify(self) -> None:
        """Should call messages().modify() with correct parameters."""
        mock_service = MagicMock()

        add_label(mock_service, "msg123", "Label_456")

        mock_service.users().messages().modify.assert_called_once_with(
            userId="me", id="msg123", body={"addLabelIds": ["Label_456"]}
        )
        mock_service.users().messages().modify().execute.assert_called_once()


class TestDownloadAttachment:
    """Tests for attachment download."""

    def test_download_attachment_returns_bytes(self) -> None:
        """Should return decoded attachment bytes."""
        mock_service = MagicMock()
        # "Hello, PDF!" in base64url encoding
        mock_service.users().messages().attachments().get.return_value.execute.return_value = {
            "data": "SGVsbG8sIFBERiE="
        }

        content = download_attachment(mock_service, "msg123", "att456")

        assert content == b"Hello, PDF!"

    def test_download_attachment_handles_urlsafe_base64(self) -> None:
        """Should correctly decode URL-safe base64."""
        mock_service = MagicMock()
        # Data with URL-safe base64 characters (- and _ instead of + and /)
        # "<<?>>" encodes to "PDw_Pz4-" in urlsafe base64
        mock_service.users().messages().attachments().get.return_value.execute.return_value = {
            "data": "PDw_Pz4-"
        }

        content = download_attachment(mock_service, "msg123", "att789")

        assert content == b"<<??>>"
