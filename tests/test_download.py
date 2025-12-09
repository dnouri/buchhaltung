"""Tests for download planning module."""

from datetime import UTC, datetime
from pathlib import Path

from buchhaltung.download import (
    DownloadItem,
    DownloadPlan,
    plan_download,
)
from buchhaltung.gmail import AttachmentInfo, EmailDetails


class TestDownloadPlanDataStructures:
    """Tests for download planning data structures."""

    def test_download_item_holds_attachment_info(self) -> None:
        """DownloadItem should store info for an attachment download."""
        item = DownloadItem(
            source_type="attachment",
            attachment_id="att123",
            original_filename="Invoice.pdf",
            destination=Path("/invoices/2025-q4/2025-10-15 - Vendor - 123.pdf"),
            needs_conversion=False,
        )
        assert item.source_type == "attachment"
        assert item.attachment_id == "att123"
        assert item.destination.name == "2025-10-15 - Vendor - 123.pdf"

    def test_download_item_holds_html_info(self) -> None:
        """DownloadItem should store info for HTML conversion."""
        item = DownloadItem(
            source_type="html",
            attachment_id=None,
            original_filename=None,
            destination=Path("/invoices/2025-q4/2025-10-15 - Vendor.pdf"),
            needs_conversion=True,
        )
        assert item.source_type == "html"
        assert item.attachment_id is None
        assert item.needs_conversion is True

    def test_download_plan_holds_email_and_items(self) -> None:
        """DownloadPlan should hold email info and download items."""
        items = [
            DownloadItem(
                source_type="attachment",
                attachment_id="att1",
                original_filename="Invoice.pdf",
                destination=Path("/tmp/invoice.pdf"),
                needs_conversion=False,
            ),
        ]
        plan = DownloadPlan(
            email_id="msg123",
            email_subject="Your invoice",
            email_date=datetime(2025, 10, 15, tzinfo=UTC),
            vendor="Anthropic",
            items=items,
        )
        assert plan.email_id == "msg123"
        assert plan.vendor == "Anthropic"
        assert len(plan.items) == 1


class TestPlanDownload:
    """Tests for the plan_download function."""

    def test_plan_download_with_pdf_attachment(self, tmp_path: Path) -> None:
        """Should plan to download PDF attachment."""
        email = EmailDetails(
            id="msg1",
            subject="Your invoice from Anthropic",
            sender_name="Anthropic",
            sender_email="billing@anthropic.com",
            date=datetime(2025, 10, 15, tzinfo=UTC),
            attachments=[
                AttachmentInfo(
                    id="att1",
                    filename="Invoice-ABC123.pdf",
                    mime_type="application/pdf",
                    size=12345,
                ),
            ],
            html_body=None,
        )

        plan = plan_download(email, tmp_path)

        assert plan.email_id == "msg1"
        assert plan.vendor == "Anthropic"
        assert len(plan.items) == 1
        item = plan.items[0]
        assert item.source_type == "attachment"
        assert item.attachment_id == "att1"
        assert item.needs_conversion is False
        assert "2025-10-15" in item.destination.name
        assert "Anthropic" in item.destination.name
        assert item.destination.suffix == ".pdf"
        assert "2025-q4" in str(item.destination)

    def test_plan_download_with_multiple_attachments(self, tmp_path: Path) -> None:
        """Should plan to download all PDF attachments with unique names."""
        email = EmailDetails(
            id="msg1",
            subject="Your receipt from Anthropic, PBC",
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
                AttachmentInfo(
                    id="att2",
                    filename="Receipt-9876-5432.pdf",
                    mime_type="application/pdf",
                    size=6789,
                ),
            ],
            html_body=None,
        )

        plan = plan_download(email, tmp_path)

        assert len(plan.items) == 2
        assert all(item.source_type == "attachment" for item in plan.items)
        # Each should have unique filename
        filenames = [item.destination.name for item in plan.items]
        assert len(set(filenames)) == 2, f"Filenames should be unique: {filenames}"
        # First attachment extracts invoice number from Invoice-XXX-XXX pattern
        assert "ABC12345-0001" in filenames[0]
        # Second attachment uses original filename stem since no pattern matches
        assert "Receipt-9876-5432" in filenames[1]

    def test_plan_download_html_when_no_attachments(self, tmp_path: Path) -> None:
        """Should plan HTML conversion when no PDF attachments."""
        email = EmailDetails(
            id="msg1",
            subject="Your invoice from Apple",
            sender_name="Apple",
            sender_email="no_reply@email.apple.com",
            date=datetime(2025, 10, 15, tzinfo=UTC),
            attachments=[],
            html_body="<html><body>Invoice content</body></html>",
        )

        plan = plan_download(email, tmp_path)

        assert len(plan.items) == 1
        item = plan.items[0]
        assert item.source_type == "html"
        assert item.attachment_id is None
        assert item.needs_conversion is True
        assert item.destination.suffix == ".pdf"
        assert "Apple" in item.destination.name

    def test_plan_download_skips_non_pdf_attachments(self, tmp_path: Path) -> None:
        """Should skip non-PDF attachments, fall back to HTML."""
        email = EmailDetails(
            id="msg1",
            subject="Your invoice",
            sender_name="Some Company",
            sender_email="info@example.com",
            date=datetime(2025, 10, 15, tzinfo=UTC),
            attachments=[
                AttachmentInfo(
                    id="att1",
                    filename="logo.png",
                    mime_type="image/png",
                    size=1234,
                ),
            ],
            html_body="<html><body>Invoice</body></html>",
        )

        plan = plan_download(email, tmp_path)

        assert len(plan.items) == 1
        assert plan.items[0].source_type == "html"

    def test_plan_download_empty_when_no_content(self, tmp_path: Path) -> None:
        """Should return empty plan when no PDFs and no HTML."""
        email = EmailDetails(
            id="msg1",
            subject="Your invoice",
            sender_name="Some Company",
            sender_email="info@example.com",
            date=datetime(2025, 10, 15, tzinfo=UTC),
            attachments=[],
            html_body=None,
        )

        plan = plan_download(email, tmp_path)

        assert len(plan.items) == 0

    def test_plan_download_uses_invoice_number_in_filename(self, tmp_path: Path) -> None:
        """Should extract invoice number for filename."""
        email = EmailDetails(
            id="msg1",
            subject="Hetzner Online GmbH - Invoice 084000447849",
            sender_name="Hetzner",
            sender_email="support@hetzner.com",
            date=datetime(2025, 9, 20, tzinfo=UTC),
            attachments=[
                AttachmentInfo(
                    id="att1",
                    filename="Hetzner_2025-09-20_084000447849.pdf",
                    mime_type="application/pdf",
                    size=12345,
                ),
            ],
            html_body=None,
        )

        plan = plan_download(email, tmp_path)

        item = plan.items[0]
        # Should have invoice number in filename
        assert "084000447849" in item.destination.name
        assert "Hetzner" in item.destination.name

    def test_plan_download_correct_quarter_folder(self, tmp_path: Path) -> None:
        """Should place file in correct quarterly folder."""
        # Q1 email
        email_q1 = EmailDetails(
            id="msg1",
            subject="Invoice",
            sender_name="Test",
            sender_email="test@example.com",
            date=datetime(2025, 2, 15, tzinfo=UTC),
            attachments=[
                AttachmentInfo(
                    id="att1",
                    filename="invoice.pdf",
                    mime_type="application/pdf",
                    size=100,
                ),
            ],
            html_body=None,
        )

        plan_q1 = plan_download(email_q1, tmp_path)
        assert "2025-q1" in str(plan_q1.items[0].destination)

        # Q4 email
        email_q4 = EmailDetails(
            id="msg2",
            subject="Invoice",
            sender_name="Test",
            sender_email="test@example.com",
            date=datetime(2025, 11, 15, tzinfo=UTC),
            attachments=[
                AttachmentInfo(
                    id="att1",
                    filename="invoice.pdf",
                    mime_type="application/pdf",
                    size=100,
                ),
            ],
            html_body=None,
        )

        plan_q4 = plan_download(email_q4, tmp_path)
        assert "2025-q4" in str(plan_q4.items[0].destination)


class TestPlanDownloadExistingFiles:
    """Tests for handling existing files."""

    def test_plan_download_marks_existing_files(self, tmp_path: Path) -> None:
        """Should mark items where destination already exists."""
        # Use a real-world pattern that extract_invoice_number recognizes
        # Anthropic sends: Invoice-594F5157-0005.pdf
        quarter_dir = tmp_path / "2025-q4"
        quarter_dir.mkdir()
        existing_file = quarter_dir / "2025-10-15 - Anthropic - 594F5157-0005.pdf"
        existing_file.write_bytes(b"existing content")

        email = EmailDetails(
            id="msg1",
            subject="Your invoice",
            sender_name="Anthropic",
            sender_email="billing@anthropic.com",
            date=datetime(2025, 10, 15, tzinfo=UTC),
            attachments=[
                AttachmentInfo(
                    id="att1",
                    filename="Invoice-594F5157-0005.pdf",
                    mime_type="application/pdf",
                    size=12345,
                ),
            ],
            html_body=None,
        )

        plan = plan_download(email, tmp_path)

        assert len(plan.items) == 1
        assert plan.items[0].already_exists is True

    def test_plan_download_marks_new_files(self, tmp_path: Path) -> None:
        """Should mark items where destination doesn't exist."""
        email = EmailDetails(
            id="msg1",
            subject="Your invoice",
            sender_name="Anthropic",
            sender_email="billing@anthropic.com",
            date=datetime(2025, 10, 15, tzinfo=UTC),
            attachments=[
                AttachmentInfo(
                    id="att1",
                    filename="Invoice-ABC123.pdf",
                    mime_type="application/pdf",
                    size=12345,
                ),
            ],
            html_body=None,
        )

        plan = plan_download(email, tmp_path)

        assert len(plan.items) == 1
        assert plan.items[0].already_exists is False
