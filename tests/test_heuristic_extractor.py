"""Unit tests for deterministic invoice and contact sheet parsing."""

from decimal import Decimal

from docparse.domain.schemas import DocumentType, ExtractionStrategy, ResolvedDocumentType
from docparse.services.heuristic_extractor import extract_heuristic


def test_extracts_invoice_fields_and_line_items() -> None:
    text = """
    Invoice No: INV-2026-0412
    Issue Date: 2026-12-10
    Due Date: 2026-12-24
    Vendor: Northwind Cloud Services
    Bill To: Riviera Logistics LLC

    API Integration Setup | 1 | 450.00 | 450.00
    Automated Report Pipeline | 2 | 175.00 | 350.00
    Subtotal: $800.00
    Tax (0%): $0.00
    Total Due: $800.00
    """
    result = extract_heuristic(text, DocumentType.AUTO)

    assert result.document_type == ResolvedDocumentType.INVOICE
    assert result.strategy == ExtractionStrategy.HEURISTIC
    assert result.invoice is not None
    assert result.invoice.invoice_number == "INV-2026-0412"
    assert result.invoice.currency == "USD"
    assert result.invoice.total == Decimal("800.00")
    assert len(result.invoice.line_items) == 2
    assert result.invoice.line_items[1].quantity == Decimal("2.00")
    assert not result.warnings


def test_warns_when_invoice_total_mismatches_line_items() -> None:
    text = """
    Invoice No: INV-99
    Item A | 1 | 100.00 | 100.00
    Total Due: $150.00
    """
    result = extract_heuristic(text, DocumentType.INVOICE)
    assert any("does not match parsed total" in w for w in result.warnings)


def test_handles_european_decimal_format() -> None:
    text = """
    Invoice No: EU-2026-01
    Consulting | 1 | 1.250,50 | 1.250,50
    Total Due: €1.250,50
    """
    result = extract_heuristic(text, DocumentType.AUTO)
    assert result.invoice is not None
    assert result.invoice.currency == "EUR"
    assert result.invoice.total == Decimal("1250.50")


def test_extracts_and_deduplicates_contacts() -> None:
    text = """
    Name | Company | Role | Email | Phone
    Olena Kovalenko | GreenGrid Energy | Ops Lead | olena@greengrid.example | +380 50 111 2233
    Marko Savchenko | Rivne Logistics | CTO | marko@rivnelogistics.example | +380 67 444 5566
    Olena Kovalenko | GreenGrid Energy | Ops Lead | OLENA@greengrid.example | +380 50 111 2233
    """
    result = extract_heuristic(text, DocumentType.AUTO)

    assert result.document_type == ResolvedDocumentType.CONTACTS
    assert result.contacts is not None
    assert len(result.contacts.contacts) == 2
    assert result.contacts.contacts[0].email == "olena@greengrid.example"
    assert result.contacts.contacts[0].phone == "+380501112233"
