"""Filename generation for invoices.

This module handles the extraction of vendor names and invoice numbers
from email metadata, and generates standardized filenames for downloaded
invoices.

Filename format: YYYY-MM-DD - Vendor - InvoiceNumber.ext
"""

import re
from datetime import date

from buchhaltung.config import VendorRule

# Maximum filename length (leaving room for path)
MAX_FILENAME_LENGTH = 180

# Generic sender names that indicate we should look elsewhere for vendor name.
# These are email conventions, not language-specific.
BAD_SENDER_NAMES = frozenset(
    [
        "noreply",
        "no-reply",
        "no_reply",
        "donotreply",
        "do-not-reply",
        "service",
        "support",
        "billing",
        "info",
        "contact",
        "admin",
        "hello",
        "mail",
        "email",
        "notify",
        "notification",
        "notifications",
        "invoices",
        "invoice",
        "receipt",
        "receipts",
        "faktura",
        "accounting",
        "accounts",
        "finance",
        "sales",
    ]
)

# Platform/intermediary domains to skip when extracting vendor from domain.
PLATFORM_DOMAINS = frozenset(
    [
        "fortnox",
        "inexchange",
        "gmail",
        "outlook",
        "yahoo",
        "hotmail",
    ]
)


def match_vendor_rules(rules: list[VendorRule], sender_name: str, sender_email: str) -> str | None:
    """
    Check if any vendor rule matches the email sender.

    Matches `contains` pattern case-insensitively against:
    - Sender display name
    - Full email address (including domain)

    First matching rule wins.

    Args:
        rules: List of vendor rules from config
        sender_name: The sender's display name
        sender_email: The sender's email address

    Returns:
        Vendor name from matching rule, or None if no match.
    """
    sender_name_lower = sender_name.lower() if sender_name else ""
    email_lower = sender_email.lower() if sender_email else ""

    for rule in rules:
        pattern = rule.contains.lower()
        if pattern in sender_name_lower or pattern in email_lower:
            return rule.vendor

    return None


def _clean_company_suffix(name: str) -> str:
    """Remove common company suffixes (international legal entity types)."""
    suffixes = [
        r",?\s*(Inc\.?|LLC|Ltd\.?|Limited|GmbH|AG|AB|AS|A/S|BV|NV|SA|SRL|Pty|PLC|Corp\.?|PBC|Co\.?)$",
        r",?\s*(Oy|OÜ|UAB|SIA|Sp\.\s*z\.?\s*o\.?\s*o\.?)$",  # Nordic/Baltic
    ]
    for suffix in suffixes:
        name = re.sub(suffix, "", name, flags=re.IGNORECASE)
    return name.strip()


def _is_bad_sender_name(name: str) -> bool:
    """Check if a name is a generic/bad sender name."""
    if not name or len(name) < 2:
        return True
    name_lower = name.lower().replace(" ", "").replace("-", "").replace("_", "")
    # Also check if it looks like an email address
    return "@" in name or name_lower in BAD_SENDER_NAMES


def _extract_from_sender_name(sender_name: str) -> str | None:
    """Try to extract vendor from sender display name."""
    if not sender_name or "@" in sender_name:
        return None

    name = _clean_company_suffix(sender_name)

    # Handle "Department - Company Name" format (e.g., "Accounting - Acme Corp")
    if " - " in name:
        parts = name.split(" - ")
        for part in parts:
            cleaned = _clean_company_suffix(part.strip())
            if not _is_bad_sender_name(cleaned) and len(cleaned) > 2:
                return cleaned

    if not _is_bad_sender_name(name):
        return name

    return None


def _extract_from_subject(subject: str) -> str | None:
    """Extract capitalized entity (likely company name) from subject."""
    # Look for capitalized sequences that look like company names
    # Include uppercase letters and common chars in company names
    matches = re.findall(r"\b([A-Z][a-zäöüéèêA-Z]*(?:[\s&]+[A-Z][a-zäöüéèêA-Z]*)*)\b", subject)

    skip_words = {
        "your",
        "the",
        "from",
        "for",
        "and",
        "this",
        "new",
        "payment",
        "invoice",
        "receipt",
        "order",
        "statement",
        "transaction",
        "inkommande",
        "faktura",
        "ab",
        "as",  # Common words + company suffixes
    }

    for match in matches:
        cleaned = _clean_company_suffix(match.strip())
        if cleaned.lower() not in skip_words and len(cleaned) > 2:
            return cleaned

    return None


def _extract_from_domain(sender_email: str) -> str | None:
    """Extract vendor name from email domain."""
    if not sender_email or "@" not in sender_email:
        return None

    domain = sender_email.split("@")[1].lower()
    parts = domain.split(".")

    if len(parts) >= 2:
        main_part = parts[-2]  # e.g., "acme" from "billing@acme.com"

        if main_part in PLATFORM_DOMAINS:
            return None

        if not _is_bad_sender_name(main_part) and len(main_part) > 2:
            return main_part.title()

    return None


def heuristic_extract_vendor(sender_name: str, sender_email: str, subject: str) -> str:
    """
    Extract vendor name using language-agnostic heuristics.

    Tries these strategies in order:
    1. Sender display name (if not generic like "noreply")
    2. Capitalized entity in subject line
    3. Email domain (if not an invoicing platform)

    Args:
        sender_name: The sender's display name
        sender_email: The sender's email address
        subject: The email subject line

    Returns:
        Extracted vendor name, or "Unknown" if nothing found.
    """
    # Strategy 1: Sender display name
    vendor = _extract_from_sender_name(sender_name)
    if vendor:
        return vendor

    # Strategy 2: Capitalized entity in subject
    vendor = _extract_from_subject(subject)
    if vendor:
        return vendor

    # Strategy 3: Email domain
    vendor = _extract_from_domain(sender_email)
    if vendor:
        return vendor

    return "Unknown"


def extract_vendor(
    sender_name: str,
    sender_email: str,
    subject: str,
    *,
    vendor_rules: list[VendorRule] | None = None,
) -> str:
    """
    Extract vendor name using config rules and heuristics.

    First checks config rules (if provided), then falls back to
    language-agnostic heuristics.

    Args:
        sender_name: The sender's display name
        sender_email: The sender's email address
        subject: The email subject line
        vendor_rules: Optional list of config rules to check first

    Returns:
        Extracted vendor name suitable for use in filenames.
    """
    # Try config rules first
    if vendor_rules:
        vendor = match_vendor_rules(vendor_rules, sender_name, sender_email)
        if vendor:
            return vendor

    # Fall back to heuristics
    return heuristic_extract_vendor(sender_name, sender_email, subject)


def extract_invoice_number(subject: str, attachment_filenames: list[str]) -> str | None:
    """
    Extract invoice/receipt number from email subject or attachment names.

    Tries multiple patterns in order of specificity, preferring
    attachment filenames over subject line.

    Args:
        subject: The email subject line
        attachment_filenames: List of attachment filenames

    Returns:
        Extracted invoice number, or None if not found.
    """
    # Patterns to try, in order of preference
    # Each pattern should have one capture group for the invoice number
    attachment_patterns = [
        # Alphanumeric with dashes: Invoice-ABC123-0001.pdf
        (r"Invoice-([A-Z0-9]+-[A-Z0-9]+)\.pdf", None),
        # Date-prefixed: Vendor_2025-01-20_123456.pdf
        (r"_\d{4}-\d{2}-\d{2}_(\d+)\.pdf", None),
        # Single letter prefix: G123456789.pdf
        (r"^([A-Z]\d{6,})\.pdf$", None),
        # Word_Number: Invoice_418.pdf, Faktura_12345.pdf
        (r"[A-Za-z]+[_-](\d+)\.pdf$", None),
        # Multi-part numeric: 123456789.999999.pdf (take first part)
        (r"^(\d{8,})\..*\.pdf$", None),
        # Pure numeric filename: 12345678.pdf (5+ digits)
        (r"^(\d{5,})\.pdf$", None),
    ]

    subject_patterns = [
        # Explicit invoice reference: #INV-2025-001234 or Invoice #12345
        (r"#([A-Z]{2,}-\d{4}-\d+)", None),
        (r"[Ii]nvoice\s*#?\s*([A-Z]?\d{6,})", None),
        # Letter-prefixed invoice: "invoice G123456789"
        (r"invoice\s+([A-Z]\d{8,})", re.IGNORECASE),
    ]

    # Try attachment patterns first (more reliable)
    for filename in attachment_filenames:
        for pattern, flags in attachment_patterns:
            match = re.search(pattern, filename, flags or 0)
            if match:
                return match.group(1)

    # Then try subject patterns
    for pattern, flags in subject_patterns:
        match = re.search(pattern, subject, flags or 0)
        if match:
            return match.group(1)

    return None


def _sanitize_for_filename(text: str) -> str:
    """Remove or replace characters that are invalid in filenames."""
    # Replace path separators and other problematic chars
    text = re.sub(r'[/\\:*?"<>|]', "-", text)
    # Collapse multiple dashes/spaces
    text = re.sub(r"-+", "-", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip(" -")


def generate_filename(
    email_date: date,
    vendor: str,
    invoice_num: str | None,
    extension: str,
) -> str:
    """
    Generate a standardized filename for an invoice.

    Format: YYYY-MM-DD - Vendor - InvoiceNumber.ext
    Or:     YYYY-MM-DD - Vendor.ext (if no invoice number)

    Args:
        email_date: Date of the email
        vendor: Vendor name (will be sanitized)
        invoice_num: Invoice number (optional)
        extension: File extension without dot (e.g., "pdf")

    Returns:
        Sanitized filename ready for filesystem use.
    """
    date_str = email_date.isoformat()
    vendor_clean = _sanitize_for_filename(vendor)

    if invoice_num:
        invoice_clean = _sanitize_for_filename(invoice_num)
        filename = f"{date_str} - {vendor_clean} - {invoice_clean}.{extension}"
    else:
        filename = f"{date_str} - {vendor_clean}.{extension}"

    # Truncate if too long, preserving extension
    if len(filename) > MAX_FILENAME_LENGTH:
        ext_with_dot = f".{extension}"
        max_base = MAX_FILENAME_LENGTH - len(ext_with_dot)
        filename = filename[:max_base].rstrip(" -") + ext_with_dot

    return filename
