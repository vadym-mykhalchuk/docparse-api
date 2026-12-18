"""Unit tests for Excel and CSV export formatting and formula-injection guards."""

import csv
import io
from datetime import UTC, datetime
from decimal import Decimal

from openpyxl import load_workbook

from docparse.domain.schemas import (
    DocumentResponse,
    ExtractionPayload,
    ExtractionStrategy,
    InvoiceData,
    LineItem,
    ResolvedDocumentType,
)
from docparse.services.exporter import export_csv_bytes, export_xlsx_bytes


def _sample_invoice_doc(description: str = "API Setup") -> DocumentResponse:
    return DocumentResponse(
        id="abc123def456",
        filename="invoice.pdf",
        content_type="application/pdf",
        char_count=120,
        page_count=1,
        created_at=datetime(2026, 12, 18, tzinfo=UTC),
        extraction=ExtractionPayload(
            document_type=ResolvedDocumentType.INVOICE,
            strategy=ExtractionStrategy.HEURISTIC,
            confidence=0.95,
            invoice=InvoiceData(
                invoice_number="INV-1",
                vendor="Test Vendor",
                currency="USD",
                total=Decimal("100.00"),
                line_items=[
                    LineItem(
                        description=description,
                        quantity=Decimal("1"),
                        unit_price=Decimal("100.00"),
                        amount=Decimal("100.00"),
                    )
                ],
            ),
        ),
    )


def test_xlsx_export_creates_summary_and_line_items_sheets() -> None:
    raw = export_xlsx_bytes(_sample_invoice_doc())
    wb = load_workbook(io.BytesIO(raw))

    assert wb.sheetnames == ["Summary", "Line Items"]
    assert wb["Line Items"]["A2"].value == "API Setup"
    assert wb["Line Items"]["D2"].value == 100.0


def test_csv_export_uses_utf8_bom_and_neutralizes_formulas() -> None:
    raw = export_csv_bytes(_sample_invoice_doc(description="=cmd|' /C calc'!A0"))
    assert raw.startswith(b"\xef\xbb\xbf")

    rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
    assert rows[1][3] == "'=cmd|' /C calc'!A0"
