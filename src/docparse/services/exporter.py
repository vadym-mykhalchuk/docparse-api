"""Spreadsheet exporters (styled XLSX and Excel-friendly UTF-8-BOM CSV)."""

from __future__ import annotations

import csv
import io
from decimal import Decimal
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from docparse.domain.schemas import DocumentResponse, ResolvedDocumentType

_HEADER_FILL = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
_HEADER_FONT = Font(color="FFFFFF", bold=True)
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _safe_cell(value: Any) -> Any:
    """Neutralize spreadsheet formula injection when exporting untrusted document text."""
    if isinstance(value, str) and value.startswith(_FORMULA_PREFIXES):
        return f"'{value}"
    if isinstance(value, Decimal):
        return float(value)
    return value


def _style_sheet(ws: Any, headers: list[str], rows: list[list[Any]]) -> None:
    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = _HEADER_FILL
        cell.font = _HEADER_FONT
    for row in rows:
        ws.append([_safe_cell(item) for item in row])
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions

    for col_idx, header in enumerate(headers, start=1):
        max_len = max(
            len(str(header)),
            *(len(str(row[col_idx - 1] or "")) for row in rows),
        ) if rows else len(str(header))
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max_len + 4, 48)


def export_xlsx_bytes(doc: DocumentResponse) -> bytes:
    """Render a parsed document into a formatted Excel workbook."""
    wb = Workbook()
    payload = doc.extraction

    if payload.document_type == ResolvedDocumentType.INVOICE and payload.invoice:
        inv = payload.invoice
        summary_ws = wb.active
        summary_ws.title = "Summary"
        _style_sheet(
            summary_ws,
            ["Field", "Value"],
            [
                ["Document ID", doc.id],
                ["Source File", doc.filename],
                ["Strategy", payload.strategy.value],
                ["Confidence", payload.confidence],
                ["Invoice Number", inv.invoice_number or ""],
                ["Issue Date", inv.issue_date or ""],
                ["Due Date", inv.due_date or ""],
                ["Vendor", inv.vendor or ""],
                ["Customer", inv.customer or ""],
                ["Currency", inv.currency],
                ["Subtotal", inv.subtotal if inv.subtotal is not None else ""],
                ["Tax", inv.tax if inv.tax is not None else ""],
                ["Total", inv.total if inv.total is not None else ""],
            ],
        )
        items_ws = wb.create_sheet("Line Items")
        _style_sheet(
            items_ws,
            ["Description", "Quantity", "Unit Price", "Amount", "Currency"],
            [
                [item.description, item.quantity, item.unit_price, item.amount, inv.currency]
                for item in inv.line_items
            ],
        )
    else:
        contacts_ws = wb.active
        contacts_ws.title = "Contacts"
        records = payload.contacts.contacts if payload.contacts else []
        _style_sheet(
            contacts_ws,
            ["Full Name", "Company", "Role", "Email", "Phone"],
            [
                [
                    rec.full_name or "",
                    rec.company or "",
                    rec.role or "",
                    rec.email or "",
                    rec.phone or "",
                ]
                for rec in records
            ],
        )

    if payload.warnings:
        warn_ws = wb.create_sheet("Warnings")
        _style_sheet(warn_ws, ["Warning"], [[w] for w in payload.warnings])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_csv_bytes(doc: DocumentResponse) -> bytes:
    """Export tabular rows as UTF-8-BOM CSV so Excel opens Cyrillic characters cleanly."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    payload = doc.extraction

    if payload.document_type == ResolvedDocumentType.INVOICE and payload.invoice:
        inv = payload.invoice
        writer.writerow(
            [
                "invoice_number",
                "vendor",
                "currency",
                "description",
                "quantity",
                "unit_price",
                "amount",
            ]
        )
        if inv.line_items:
            for item in inv.line_items:
                writer.writerow(
                    [
                        _safe_cell(inv.invoice_number or ""),
                        _safe_cell(inv.vendor or ""),
                        inv.currency,
                        _safe_cell(item.description),
                        _safe_cell(item.quantity),
                        _safe_cell(item.unit_price),
                        _safe_cell(item.amount),
                    ]
                )
        else:
            writer.writerow(
                [
                    _safe_cell(inv.invoice_number or ""),
                    _safe_cell(inv.vendor or ""),
                    inv.currency,
                    "",
                    "",
                    "",
                    _safe_cell(inv.total if inv.total is not None else ""),
                ]
            )
    else:
        writer.writerow(["full_name", "company", "role", "email", "phone"])
        records = payload.contacts.contacts if payload.contacts else []
        for rec in records:
            writer.writerow(
                [
                    _safe_cell(rec.full_name or ""),
                    _safe_cell(rec.company or ""),
                    _safe_cell(rec.role or ""),
                    _safe_cell(rec.email or ""),
                    _safe_cell(rec.phone or ""),
                ]
            )

    return buf.getvalue().encode("utf-8-sig")
