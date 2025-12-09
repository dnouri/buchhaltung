"""Tests for filename generation module."""

from datetime import date

import pytest

from buchhaltung.config import VendorRule
from buchhaltung.naming import (
    extract_invoice_number,
    extract_vendor,
    generate_filename,
    heuristic_extract_vendor,
    match_vendor_rules,
)


class TestMatchVendorRules:
    """Tests for config-based vendor rule matching."""

    def test_matches_against_sender_name(self) -> None:
        """Should match pattern against sender display name."""
        rules = [VendorRule(contains="EON", vendor="E.ON")]
        result = match_vendor_rules(rules, sender_name="EON", sender_email="info@eon.se")
        assert result == "E.ON"

    def test_matches_against_email_domain(self) -> None:
        """Should match pattern against email address."""
        rules = [VendorRule(contains="@paypal", vendor="PayPal")]
        result = match_vendor_rules(rules, sender_name="service", sender_email="service@paypal.de")
        assert result == "PayPal"

    def test_matches_case_insensitive(self) -> None:
        """Should match case-insensitively."""
        rules = [VendorRule(contains="MICROSOFT", vendor="Microsoft")]
        result = match_vendor_rules(rules, sender_name="microsoft", sender_email="info@ms.com")
        assert result == "Microsoft"

    def test_first_matching_rule_wins(self) -> None:
        """Should return vendor from first matching rule."""
        rules = [
            VendorRule(contains="google", vendor="Google"),
            VendorRule(contains="play", vendor="Play Store"),
        ]
        result = match_vendor_rules(
            rules, sender_name="Google Play", sender_email="noreply@google.com"
        )
        assert result == "Google"

    def test_returns_none_when_no_match(self) -> None:
        """Should return None when no rules match."""
        rules = [VendorRule(contains="apple", vendor="Apple")]
        result = match_vendor_rules(
            rules, sender_name="Microsoft", sender_email="info@microsoft.com"
        )
        assert result is None

    def test_empty_rules_returns_none(self) -> None:
        """Should return None when rules list is empty."""
        result = match_vendor_rules([], sender_name="Test", sender_email="test@example.com")
        assert result is None


class TestHeuristicExtractVendor:
    """Tests for language-agnostic vendor extraction heuristics."""

    @pytest.mark.parametrize(
        "sender_name,sender_email,subject,expected",
        [
            # Strategy 1: Extract from sender display name
            ("Anthropic, PBC", "billing@anthropic.com", "Your receipt", "Anthropic"),
            ("Müller Städ AB", "faktura@fortnox.se", "Faktura bifogas", "Müller Städ"),
            ("Björk & Söner AB", "faktura@fortnox.se", "Faktura", "Björk & Söner"),
            ("Google Play", "noreply@google.com", "Payment", "Google Play"),
            ("Apple", "no_reply@apple.com", "Your invoice", "Apple"),
            # Handle "Accounting - Hetzner Online GmbH" format
            (
                "Accounting - Hetzner Online GmbH",
                "billing@hetzner.com",
                "Invoice",
                "Hetzner Online",
            ),
            # Strategy 2: Extract from subject when sender is generic
            (
                "noreply",
                "noreply@inexchange.se",
                "Inkommande faktura från Avarn Security AB",
                "Avarn Security",
            ),
            # Strategy 3: Extract from domain when nothing else works
            ("noreply", "noreply@invoicing.telenor.se", "Du har en faktura", "Telenor"),
            # PayPal: sender name IS an email address, subject has no entity
            # Heuristic falls back to domain extraction
            ("service@paypal.de", "service@paypal.de", "Your payment receipt", "Paypal"),
            # Bad sender names that should be skipped
            ("service", "service@example.com", "Invoice", "Example"),
            ("billing", "billing@company.com", "Receipt", "Company"),
            ("no-reply", "no-reply@test.org", "Order", "Test"),
        ],
    )
    def test_heuristic_extracts_vendor(
        self, sender_name: str, sender_email: str, subject: str, expected: str
    ) -> None:
        """Should extract vendor using language-agnostic heuristics."""
        result = heuristic_extract_vendor(sender_name, sender_email, subject)
        assert result == expected

    def test_heuristic_returns_unknown_as_last_resort(self) -> None:
        """Should return 'Unknown' when all strategies fail."""
        result = heuristic_extract_vendor("", "", "")
        assert result == "Unknown"

    def test_heuristic_skips_platform_domains(self) -> None:
        """Should skip platform domains like fortnox, inexchange."""
        # When sender is generic and subject has no entity,
        # should NOT extract "Fortnox" from domain
        result = heuristic_extract_vendor("noreply", "noreply@fortnox.se", "Faktura")
        # Should either find something in subject or return Unknown
        assert result != "Fortnox"


class TestExtractVendorWithRulesAndHeuristics:
    """Tests for combined rules + heuristics vendor extraction."""

    def test_uses_config_rule_when_matched(self) -> None:
        """Should use vendor from config rule when pattern matches."""
        rules = [VendorRule(contains="@paypal", vendor="PayPal")]
        result = extract_vendor(
            "service@paypal.de",
            "service@paypal.de",
            "Beleg",
            vendor_rules=rules,
        )
        assert result == "PayPal"

    def test_falls_back_to_heuristics_when_no_rule_matches(self) -> None:
        """Should use heuristics when no config rule matches."""
        rules = [VendorRule(contains="@paypal", vendor="PayPal")]
        result = extract_vendor(
            "Anthropic, PBC",
            "billing@anthropic.com",
            "Your receipt",
            vendor_rules=rules,
        )
        assert result == "Anthropic"

    def test_works_without_rules(self) -> None:
        """Should work with empty rules list (pure heuristics)."""
        result = extract_vendor(
            "Apple",
            "noreply@apple.com",
            "Your invoice",
            vendor_rules=[],
        )
        assert result == "Apple"

    @pytest.mark.parametrize(
        "sender_name,sender_email,subject,expected",
        [
            # Heuristic: extract from sender name
            ("Anthropic, PBC", "billing@anthropic.com", "Your receipt", "Anthropic"),
            ("Müller Städ AB", "faktura@fortnox.se", "Faktura bifogas", "Müller Städ"),
            ("Apple", "no_reply@email.apple.com", "Your invoice", "Apple"),
            (
                "Accounting - Hetzner Online GmbH",
                "support@hetzner.com",
                "Invoice",
                "Hetzner Online",
            ),
            # Heuristic: extract from domain
            ("noreply", "noreply@invoicing.telenor.se", "Du har en faktura", "Telenor"),
            # Heuristic: extract from subject
            (
                "noreply",
                "noreply@inexchange.se",
                "Faktura från Avarn Security AB",
                "Avarn Security",
            ),
            # Fallback to cleaned sender name for unknown vendors
            ("Some Company", "info@somecompany.com", "Invoice", "Some Company"),
            ("John Doe", "john@example.com", "Your order", "John Doe"),
        ],
    )
    def test_heuristic_extraction_without_rules(
        self, sender_name: str, sender_email: str, subject: str, expected: str
    ) -> None:
        """Should extract vendor using heuristics when no rules provided."""
        result = extract_vendor(sender_name, sender_email, subject, vendor_rules=[])
        assert result == expected


class TestExtractInvoiceNumber:
    """Tests for invoice number extraction."""

    @pytest.mark.parametrize(
        "subject,attachment_filenames,expected",
        [
            # Anthropic pattern: Invoice-XXXXXXXX-XXXX.pdf
            (
                "Your receipt from Anthropic, PBC #2605-4909-9447",
                ["Invoice-594F5157-0005.pdf", "Receipt-2605-4909-9447.pdf"],
                "594F5157-0005",
            ),
            # Hetzner pattern: Hetzner_YYYY-MM-DD_XXXXXXXXXXXX.pdf
            (
                "Hetzner Online GmbH - Invoice 084000447849 (K1203131020)",
                ["Hetzner_2025-09-20_084000447849.pdf"],
                "084000447849",
            ),
            # Microsoft pattern: GXXXXXXXXX.pdf
            (
                "Your Microsoft invoice G112275954 is ready",
                ["G112275954.pdf"],
                "G112275954",
            ),
            # Telenor pattern: XXXXXXXXXXXX.999999.pdf
            (
                "Du har en ny faktura",
                ["525974909927.999999.pdf"],
                "525974909927",
            ),
            # Avarn pattern: XXXXXXXX.pdf (pure numeric filename)
            (
                "Inkommande faktura från Avarn Security AB",
                ["20533295.pdf"],
                "20533295",
            ),
            # Fortnox/Swedish pattern: Faktura_NNN.pdf (short invoice numbers)
            (
                "Faktura 418 bifogas",
                ["Faktura_418.pdf"],
                "418",
            ),
            # No clear invoice number
            (
                "Your invoice from Apple",
                [],
                None,
            ),
            # Invoice number in subject but not attachment
            (
                "Invoice #INV-2025-001234",
                [],
                "INV-2025-001234",
            ),
        ],
    )
    def test_extract_invoice_number(
        self, subject: str, attachment_filenames: list[str], expected: str | None
    ) -> None:
        """Should extract invoice number from subject or attachments."""
        result = extract_invoice_number(subject, attachment_filenames)
        assert result == expected


class TestGenerateFilename:
    """Tests for complete filename generation."""

    @pytest.mark.parametrize(
        "email_date,vendor,invoice_num,extension,expected",
        [
            # With invoice number
            (
                date(2025, 9, 24),
                "Anthropic",
                "594F5157-0005",
                "pdf",
                "2025-09-24 - Anthropic - 594F5157-0005.pdf",
            ),
            (
                date(2025, 9, 25),
                "Telenor",
                "525974909927",
                "pdf",
                "2025-09-25 - Telenor - 525974909927.pdf",
            ),
            # Without invoice number
            (
                date(2025, 9, 26),
                "Apple",
                None,
                "pdf",
                "2025-09-26 - Apple.pdf",
            ),
            # Different extension
            (
                date(2025, 8, 26),
                "Apple",
                "iCloud 2TB",
                "png",
                "2025-08-26 - Apple - iCloud 2TB.png",
            ),
            # HTML extension
            (
                date(2025, 10, 15),
                "Apple",
                None,
                "html",
                "2025-10-15 - Apple.html",
            ),
        ],
    )
    def test_generate_filename(
        self,
        email_date: date,
        vendor: str,
        invoice_num: str | None,
        extension: str,
        expected: str,
    ) -> None:
        """Should generate filename in correct format."""
        result = generate_filename(email_date, vendor, invoice_num, extension)
        assert result == expected

    def test_generate_filename_sanitizes_vendor(self) -> None:
        """Should sanitize vendor names for filesystem safety."""
        result = generate_filename(date(2025, 1, 1), "Company/Name", "123", "pdf")
        assert "/" not in result
        assert result == "2025-01-01 - Company-Name - 123.pdf"

    def test_generate_filename_truncates_long_names(self) -> None:
        """Should truncate very long filenames."""
        long_vendor = "A" * 100
        long_invoice = "B" * 100
        result = generate_filename(date(2025, 1, 1), long_vendor, long_invoice, "pdf")
        # Filename should be reasonable length (< 255 chars for most filesystems)
        assert len(result) < 200
