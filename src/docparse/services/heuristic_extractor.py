"""Deterministic regex/layout extractor used offline and as a fallback when LLM fails."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from docparse.domain.schemas import (
    ContactRecord,
    ContactsData,
    DocumentType,
    ExtractionPayload,
    ExtractionStrategy,
    InvoiceData,
    LineItem,
    ResolvedDocumentType,
)

_CURRENCY_SYMBOLS = {"$": "USD", "€": "EUR", "£": "GBP", "₴": "UAH"}
_INVOICE_HINTS = (
    "invoice",
    "receipt",
    "subtotal",
    "total due",
    "bill to",
    "рахунок",
    "до сплати",
    "сума",
)
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?<!\d)(\+?\d[\d\s().-]{7,18}\d)(?!\d)")
_AMOUNT_TOKEN_RE = re.compile(
    r"([$€£₴])?\s*(\d{1,3}(?:[.,\s]\d{3})*(?:[.,]\d{2})|\d+(?:[.,]\d{2})?)"
)

_INVOICE_NUM_RE = re.compile(
    r"(?:invoice\s*(?:no\.?|#|number)|рахунок\s*№?)\s*[:#]?\s*([A-Z0-9][A-Z0-9\-/]{2,})",
    re.IGNORECASE,
)
_DATE_RE = re.compile(
    r"(?:issue\s*date|invoice\s*date|date|дата)\s*[:\-]\s*(\d{4}-\d{2}-\d{2}|\d{2}[./]\d{2}[./]\d{4})",
    re.IGNORECASE,
)
_DUE_DATE_RE = re.compile(
    r"(?:due\s*date|payment\s*due|оплата\s*до)\s*[:\-]\s*(\d{4}-\d{2}-\d{2}|\d{2}[./]\d{2}[./]\d{4})",
    re.IGNORECASE,
)
_VENDOR_RE = re.compile(r"(?:from|vendor|supplier|seller|постачальник)\s*:\s*(.+)", re.IGNORECASE)
_CUSTOMER_RE = re.compile(
    r"(?:bill\s*to|customer|client|покупець|замовник)\s*:\s*(.+)",
    re.IGNORECASE,
)
_SUBTOTAL_RE = re.compile(
    r"^\s*(?:subtotal|sub-total|разом\s*без\s*пдв)\s*[:\-]?\s*(.+)$",
    re.IGNORECASE | re.MULTILINE,
)
_TAX_RE = re.compile(
    r"^\s*(?:tax|vat|пдв)(?:\s*\([^)]*\))?\s*[:\-]?\s*(.+)$",
    re.IGNORECASE | re.MULTILINE,
)
_TOTAL_RE = re.compile(
    r"^\s*(?:total\s*due|grand\s*total|amount\s*due|total|всього|до\s*сплати)\s*[:\-]?\s*(.+)$",
    re.IGNORECASE | re.MULTILINE,
)

# Matches rows like: "API integration | 10 | 45.00 | 450.00" or "Hosting setup  2 x 120.00  240.00"
_PIPE_ITEM_RE = re.compile(
    r"^(?P<desc>[^|\n]{2,120})\|\s*(?P<qty>\d+(?:[.,]\d+)?)\s*\|\s*(?P<unit>[$€£₴]?\s*[\d.,\s]+)\|\s*(?P<amt>[$€£₴]?\s*[\d.,\s]+)$"
)
_X_ITEM_RE = re.compile(
    r"^(?P<desc>.+?)\s{2,}(?P<qty>\d+(?:[.,]\d+)?)\s*[x×]\s*[$€£₴]?\s*(?P<unit>[\d.,]+)\s+[$€£₴]?\s*(?P<amt>[\d.,]+)$"
)


def _to_decimal(raw: str) -> Decimal | None:
    cleaned = raw.strip()
    for sym in _CURRENCY_SYMBOLS:
        cleaned = cleaned.replace(sym, "")
    cleaned = cleaned.replace(" ", "")
    # Distinguish European "1.250,50" from US "1,250.50" by inspecting the rightmost separator.
    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        parts = cleaned.split(",")
        if len(parts) == 2 and len(parts[1]) == 2:
            cleaned = f"{parts[0]}.{parts[1]}"
        else:
            cleaned = cleaned.replace(",", "")
    try:
        return Decimal(cleaned).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        return None


def _detect_currency(text: str) -> str:
    for code in ("USD", "EUR", "GBP", "UAH"):
        if re.search(rf"\b{code}\b", text, re.IGNORECASE):
            return code
    for sym, code in _CURRENCY_SYMBOLS.items():
        if sym in text:
            return code
    return "USD"


def detect_document_type(text: str, requested: DocumentType) -> ResolvedDocumentType:
    """Resolve AUTO classification from keyword density and email prevalence."""
    if requested == DocumentType.INVOICE:
        return ResolvedDocumentType.INVOICE
    if requested == DocumentType.CONTACTS:
        return ResolvedDocumentType.CONTACTS

    lowered = text.lower()
    invoice_score = sum(1 for hint in _INVOICE_HINTS if hint in lowered)
    email_count = len(_EMAIL_RE.findall(text))
    if email_count >= 2 and invoice_score < 2:
        return ResolvedDocumentType.CONTACTS
    if invoice_score >= 1:
        return ResolvedDocumentType.INVOICE
    if email_count >= 1:
        return ResolvedDocumentType.CONTACTS
    return ResolvedDocumentType.INVOICE


def extract_heuristic(text: str, requested: DocumentType) -> ExtractionPayload:
    """Run deterministic parser and return a schema-validated ExtractionPayload."""
    doc_type = detect_document_type(text, requested)
    if doc_type == ResolvedDocumentType.CONTACTS:
        return _extract_contacts(text)
    return _extract_invoice(text)


def _extract_last_amount(pattern: re.Pattern[str], text: str) -> Decimal | None:
    match = pattern.search(text)
    if not match:
        return None
    tail = match.group(1)
    tokens = _AMOUNT_TOKEN_RE.findall(tail)
    if not tokens:
        return None
    return _to_decimal(tokens[-1][1])


def _extract_invoice(text: str) -> ExtractionPayload:
    warnings: list[str] = []
    inv_num = m.group(1).strip() if (m := _INVOICE_NUM_RE.search(text)) else None
    issue_date = m.group(1).strip() if (m := _DATE_RE.search(text)) else None
    due_date = m.group(1).strip() if (m := _DUE_DATE_RE.search(text)) else None
    vendor = m.group(1).strip() if (m := _VENDOR_RE.search(text)) else None
    customer = m.group(1).strip() if (m := _CUSTOMER_RE.search(text)) else None
    currency = _detect_currency(text)

    subtotal = _extract_last_amount(_SUBTOTAL_RE, text)
    tax = _extract_last_amount(_TAX_RE, text)
    total = _extract_last_amount(_TOTAL_RE, text)

    line_items: list[LineItem] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.lower().startswith(("item |", "description |", "опис |")):
            continue
        match = _PIPE_ITEM_RE.match(line) or _X_ITEM_RE.match(line)
        if not match:
            continue
        qty = _to_decimal(match.group("qty"))
        unit_price = _to_decimal(match.group("unit"))
        amount = _to_decimal(match.group("amt"))
        if qty is None or qty <= 0 or unit_price is None or amount is None:
            continue
        line_items.append(
            LineItem(
                description=match.group("desc").strip(),
                quantity=qty,
                unit_price=unit_price,
                amount=amount,
            )
        )

    if total is None and line_items:
        computed = sum((item.amount for item in line_items), Decimal("0.00"))
        total = computed + (tax or Decimal("0.00"))
        warnings.append(
            "Total was derived from line items because no explicit total row was matched."
        )
    elif total is not None and line_items:
        line_sum = sum((item.amount for item in line_items), Decimal("0.00"))
        expected = line_sum + (tax or Decimal("0.00"))
        if abs(expected - total) > Decimal("0.05"):
            warnings.append(
                f"Sum of line items + tax ({expected}) does not match parsed total ({total})."
            )

    if inv_num is None:
        warnings.append("Invoice number was not detected.")
    if not line_items:
        warnings.append("No tabular line items matched heuristic patterns.")

    score_hits = sum(
        [
            inv_num is not None,
            issue_date is not None,
            vendor is not None,
            total is not None,
            bool(line_items),
        ]
    )
    confidence = round(min(0.95, 0.25 + score_hits * 0.14), 2)

    return ExtractionPayload(
        document_type=ResolvedDocumentType.INVOICE,
        strategy=ExtractionStrategy.HEURISTIC,
        warnings=warnings,
        confidence=confidence,
        invoice=InvoiceData(
            invoice_number=inv_num,
            issue_date=issue_date,
            due_date=due_date,
            vendor=vendor,
            customer=customer,
            currency=currency,
            subtotal=subtotal,
            tax=tax,
            total=total,
            line_items=line_items,
        ),
    )


def _extract_contacts(text: str) -> ExtractionPayload:
    warnings: list[str] = []
    contacts: list[ContactRecord] = []
    seen_keys: set[tuple[str, str]] = set()

    for raw_line in text.splitlines():
        line = raw_line.strip(" \t•-*")
        if not line:
            continue
        email_match = _EMAIL_RE.search(line)
        phone_match = _PHONE_RE.search(line)
        if not email_match and not phone_match:
            continue

        email = email_match.group(0).lower() if email_match else None
        phone = re.sub(r"[^\d+]", "", phone_match.group(1)) if phone_match else None
        dedup_key = (email or "", phone or "")
        if dedup_key in seen_keys:
            continue
        seen_keys.add(dedup_key)

        remainder = line
        if email_match:
            remainder = remainder.replace(email_match.group(0), "")
        if phone_match:
            remainder = remainder.replace(phone_match.group(1), "")

        parts = [
            part.strip(" ,;|-—")
            for part in re.split(r"[|;,]|\s+-\s+|\s+—\s+", remainder)
            if part.strip(" ,;|-—")
        ]
        # Skip obvious CSV/table header lines accidentally matched by broad phone regexes.
        if parts and parts[0].lower() in {"name", "full name", "contact", "ім'я"}:
            continue

        contacts.append(
            ContactRecord(
                full_name=parts[0] if len(parts) >= 1 else None,
                company=parts[1] if len(parts) >= 2 else None,
                role=parts[2] if len(parts) >= 3 else None,
                email=email,
                phone=phone,
            )
        )

    if not contacts:
        warnings.append("No contact rows with an email address or phone number were found.")

    confidence = round(0.88 if contacts else 0.2, 2)
    return ExtractionPayload(
        document_type=ResolvedDocumentType.CONTACTS,
        strategy=ExtractionStrategy.HEURISTIC,
        warnings=warnings,
        confidence=confidence,
        contacts=ContactsData(contacts=contacts),
    )
