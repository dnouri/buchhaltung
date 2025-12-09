"""Gmail API operations."""

import base64
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parseaddr, parsedate_to_datetime
from pathlib import Path
from typing import Any

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

# Gmail API scope for reading and modifying emails
SCOPES = ["https://www.googleapis.com/auth/gmail.modify"]


class GmailError(Exception):
    """Raised when Gmail operations fail."""

    pass


@dataclass(frozen=True)
class EmailInfo:
    """Lightweight email metadata for listing."""

    id: str
    subject: str
    sender_name: str
    sender_email: str
    date: datetime
    has_attachments: bool


@dataclass(frozen=True)
class AttachmentInfo:
    """Metadata for an email attachment."""

    id: str
    filename: str
    mime_type: str
    size: int


@dataclass(frozen=True)
class EmailDetails:
    """Complete email data including body and attachments."""

    id: str
    subject: str
    sender_name: str
    sender_email: str
    date: datetime
    attachments: list[AttachmentInfo]
    html_body: str | None


def get_gmail_service(
    credentials_path: Path, token_path: Path
) -> Any:  # Returns gmail service resource
    """
    Get an authenticated Gmail API service.

    Args:
        credentials_path: Path to OAuth credentials.json
        token_path: Path to store/load token.json

    Returns:
        Gmail API service resource.

    Raises:
        GmailError: If authentication fails.
    """
    if not credentials_path.exists():
        raise GmailError(
            f"credentials.json not found at {credentials_path}\n"
            "Please download OAuth credentials from Google Cloud Console:\n"
            "https://console.cloud.google.com/apis/credentials"
        )

    creds: Credentials | None = None

    # Load existing token if available
    if token_path.exists():
        creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)

    # Refresh or get new credentials if needed
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
            except Exception as e:
                # Refresh failed, need to re-authenticate
                creds = None
                raise GmailError(f"Token refresh failed: {e}. Please re-authenticate.") from e

        if not creds:
            flow = InstalledAppFlow.from_client_secrets_file(str(credentials_path), SCOPES)
            creds = flow.run_local_server(port=0)

        # Save credentials for next run
        token_path.parent.mkdir(parents=True, exist_ok=True)
        with open(token_path, "w") as f:
            f.write(creds.to_json())

    return build("gmail", "v1", credentials=creds)


def _get_header(headers: list[dict[str, str]], name: str) -> str:
    """Extract a header value by name (case-insensitive)."""
    for header in headers:
        if header.get("name", "").lower() == name.lower():
            return header.get("value", "")
    return ""


def _has_attachments(payload: dict[str, Any]) -> bool:
    """Check if an email payload has attachments."""
    if payload.get("filename") and payload.get("body", {}).get("attachmentId"):
        return True
    return any(_has_attachments(part) for part in payload.get("parts", []))


def _parse_email_info(message: dict[str, Any]) -> EmailInfo:
    """Parse Gmail API message into EmailInfo."""
    payload = message.get("payload", {})
    headers = payload.get("headers", [])

    # Parse sender
    from_header = _get_header(headers, "From")
    sender_name, sender_email = parseaddr(from_header)
    if not sender_name:
        sender_name = sender_email.split("@")[0] if sender_email else ""

    # Parse date
    date_str = _get_header(headers, "Date")
    try:
        email_date = parsedate_to_datetime(date_str)
        if email_date.tzinfo is None:
            email_date = email_date.replace(tzinfo=UTC)
        else:
            email_date = email_date.astimezone(UTC)
    except (ValueError, TypeError):
        email_date = datetime.now(UTC)

    return EmailInfo(
        id=message["id"],
        subject=_get_header(headers, "Subject"),
        sender_name=sender_name,
        sender_email=sender_email,
        date=email_date,
        has_attachments=_has_attachments(payload),
    )


def search_emails(service: Any, query: str, max_results: int = 100) -> list[EmailInfo]:
    """
    Search for emails matching a query.

    Args:
        service: Gmail API service resource
        query: Gmail search query string
        max_results: Maximum number of results to return

    Returns:
        List of EmailInfo objects for matching emails.
    """
    messages: list[dict[str, Any]] = []
    page_token: str | None = None

    # Fetch message IDs with pagination
    while True:
        request = (
            service.users()
            .messages()
            .list(
                userId="me",
                q=query,
                maxResults=min(max_results - len(messages), 100),
                pageToken=page_token,
            )
        )
        response = request.execute()

        messages.extend(response.get("messages", []))
        page_token = response.get("nextPageToken")

        if not page_token or len(messages) >= max_results:
            break

    if not messages:
        return []

    # Fetch details for each message
    # Note: Using "metadata" format for speed. This means has_attachments
    # will always be False (attachment info requires "full" format).
    # The download command fetches full details for actual processing.
    emails: list[EmailInfo] = []
    for msg in messages[:max_results]:
        details = (
            service.users()
            .messages()
            .get(
                userId="me",
                id=msg["id"],
                format="metadata",
                metadataHeaders=["From", "Subject", "Date"],
            )
            .execute()
        )
        emails.append(_parse_email_info(details))

    return emails


def _find_attachments(payload: dict[str, Any]) -> list[AttachmentInfo]:
    """Recursively find all attachments in an email payload."""
    attachments: list[AttachmentInfo] = []

    if payload.get("filename") and payload.get("body", {}).get("attachmentId"):
        attachments.append(
            AttachmentInfo(
                id=payload["body"]["attachmentId"],
                filename=payload["filename"],
                mime_type=payload.get("mimeType", "application/octet-stream"),
                size=payload.get("body", {}).get("size", 0),
            )
        )

    for part in payload.get("parts", []):
        attachments.extend(_find_attachments(part))

    return attachments


def _find_html_body(payload: dict[str, Any]) -> str | None:
    """Recursively find HTML body content in an email payload."""
    if payload.get("mimeType") == "text/html":
        data = payload.get("body", {}).get("data", "")
        if data:
            return base64.urlsafe_b64decode(data).decode("utf-8", errors="replace")

    for part in payload.get("parts", []):
        html = _find_html_body(part)
        if html:
            return html

    return None


def get_email_details(service: Any, email_id: str) -> EmailDetails:
    """
    Fetch complete details for a single email.

    Args:
        service: Gmail API service resource
        email_id: The email message ID

    Returns:
        EmailDetails with full content and attachments.
    """
    message = service.users().messages().get(userId="me", id=email_id, format="full").execute()

    payload = message.get("payload", {})
    headers = payload.get("headers", [])

    # Parse sender
    from_header = _get_header(headers, "From")
    sender_name, sender_email = parseaddr(from_header)
    if not sender_name:
        sender_name = sender_email.split("@")[0] if sender_email else ""

    # Parse date
    date_str = _get_header(headers, "Date")
    try:
        email_date = parsedate_to_datetime(date_str)
        if email_date.tzinfo is None:
            email_date = email_date.replace(tzinfo=UTC)
        else:
            email_date = email_date.astimezone(UTC)
    except (ValueError, TypeError):
        email_date = datetime.now(UTC)

    return EmailDetails(
        id=message["id"],
        subject=_get_header(headers, "Subject"),
        sender_name=sender_name,
        sender_email=sender_email,
        date=email_date,
        attachments=_find_attachments(payload),
        html_body=_find_html_body(payload),
    )


def get_label_id(service: Any, label_name: str) -> str | None:
    """
    Get the ID for a Gmail label by name.

    Args:
        service: Gmail API service resource
        label_name: The label name to look up

    Returns:
        Label ID if found, None otherwise.
    """
    result = service.users().labels().list(userId="me").execute()
    labels = result.get("labels", [])

    for label in labels:
        if label.get("name") == label_name:
            return label.get("id")

    return None


def add_label(service: Any, email_id: str, label_id: str) -> None:
    """
    Add a label to an email.

    Args:
        service: Gmail API service resource
        email_id: The email message ID
        label_id: The label ID to add
    """
    service.users().messages().modify(
        userId="me", id=email_id, body={"addLabelIds": [label_id]}
    ).execute()


def download_attachment(service: Any, email_id: str, attachment_id: str) -> bytes:
    """
    Download an attachment from an email.

    Args:
        service: Gmail API service resource
        email_id: The email message ID
        attachment_id: The attachment ID

    Returns:
        Raw bytes of the attachment.
    """
    attachment = (
        service.users()
        .messages()
        .attachments()
        .get(userId="me", messageId=email_id, id=attachment_id)
        .execute()
    )

    # Gmail API returns base64url-encoded data
    return base64.urlsafe_b64decode(attachment["data"])
