"""Download planning module.

This module contains the business logic for planning invoice downloads.
It determines what files to download, where to save them, and whether
conversion is needed - all as a pure function that returns a plan.

The actual I/O (downloading, saving) is done by the CLI based on the plan.
"""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal

from buchhaltung.config import VendorRule
from buchhaltung.files import get_quarter
from buchhaltung.gmail import EmailDetails
from buchhaltung.naming import extract_invoice_number, extract_vendor, generate_filename

# MIME types we consider as downloadable PDFs
PDF_MIME_TYPES = frozenset(
    [
        "application/pdf",
        "application/x-pdf",
    ]
)


@dataclass(frozen=True)
class DownloadItem:
    """
    Represents a single item to download from an email.

    Can be either an attachment or HTML body to convert.
    """

    source_type: Literal["attachment", "html"]
    attachment_id: str | None  # Only for attachments
    original_filename: str | None  # Original attachment filename
    destination: Path  # Where to save the file
    needs_conversion: bool  # True if HTML->PDF conversion needed
    already_exists: bool = False  # True if destination file already exists


@dataclass(frozen=True)
class DownloadPlan:
    """
    Complete download plan for a single email.

    Contains all the information needed to download/convert
    invoice files from the email.
    """

    email_id: str
    email_subject: str
    email_date: datetime
    vendor: str
    items: list[DownloadItem]


def plan_download(
    email: EmailDetails,
    base_dir: Path,
    *,
    vendor_rules: list[VendorRule] | None = None,
) -> DownloadPlan:
    """
    Create a download plan for an email.

    Analyzes the email to determine:
    - What files to download (PDF attachments or HTML body)
    - Where to save them (quarterly folder with proper filename)
    - Whether conversion is needed

    Args:
        email: Email details including attachments and HTML body
        base_dir: Base directory for invoice storage
        vendor_rules: Optional config rules for vendor name extraction

    Returns:
        DownloadPlan with all items to download/convert
    """
    # Extract vendor and invoice number for filename generation
    vendor = extract_vendor(
        email.sender_name,
        email.sender_email,
        email.subject,
        vendor_rules=vendor_rules,
    )
    attachment_filenames = [att.filename for att in email.attachments]
    invoice_number = extract_invoice_number(email.subject, attachment_filenames)

    # Determine quarter folder
    email_date = email.date.date() if isinstance(email.date, datetime) else email.date
    quarter = get_quarter(email_date)
    quarter_dir = base_dir / quarter

    # Find PDF attachments
    pdf_attachments = [att for att in email.attachments if att.mime_type in PDF_MIME_TYPES]

    items: list[DownloadItem] = []

    if pdf_attachments:
        # Download all PDF attachments
        # Track used invoice numbers to avoid duplicates
        used_invoice_nums: set[str] = set()

        for att in pdf_attachments:
            # Use attachment-specific invoice number if available
            att_invoice = extract_invoice_number(email.subject, [att.filename])
            inv_num = att_invoice or invoice_number

            # For multiple attachments, ensure unique filenames
            if len(pdf_attachments) > 1:
                if inv_num is None:
                    # Use original filename stem for attachments without invoice number
                    inv_num = Path(att.filename).stem
                elif inv_num in used_invoice_nums:
                    # Add original filename to distinguish duplicates
                    inv_num = f"{inv_num}-{Path(att.filename).stem}"

            if inv_num:
                used_invoice_nums.add(inv_num)

            filename = generate_filename(email_date, vendor, inv_num, "pdf")
            destination = quarter_dir / filename

            items.append(
                DownloadItem(
                    source_type="attachment",
                    attachment_id=att.id,
                    original_filename=att.filename,
                    destination=destination,
                    needs_conversion=False,
                    already_exists=destination.exists(),
                )
            )
    elif email.html_body:
        # No PDF attachments - convert HTML to PDF
        filename = generate_filename(email_date, vendor, invoice_number, "pdf")
        destination = quarter_dir / filename

        items.append(
            DownloadItem(
                source_type="html",
                attachment_id=None,
                original_filename=None,
                destination=destination,
                needs_conversion=True,
                already_exists=destination.exists(),
            )
        )

    return DownloadPlan(
        email_id=email.id,
        email_subject=email.subject,
        email_date=email.date,
        vendor=vendor,
        items=items,
    )
