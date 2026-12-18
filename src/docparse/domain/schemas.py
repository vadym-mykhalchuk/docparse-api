"""Pydantic v2 contracts shared across extraction, persistence, export, and HTTP routes."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class DocumentType(StrEnum):
    AUTO = "auto"
    INVOICE = "invoice"
    CONTACTS = "contacts"


class ResolvedDocumentType(StrEnum):
    INVOICE = "invoice"
    CONTACTS = "contacts"


class ExtractionStrategy(StrEnum):
    HEURISTIC = "heuristic"
    LLM = "llm"
    LLM_FALLBACK_HEURISTIC = "llm_fallback_heuristic"


class LineItem(BaseModel):
    """Single billed row on an invoice."""

    model_config = ConfigDict(str_strip_whitespace=True)

    description: str = Field(..., min_length=1, max_length=300)
    quantity: Decimal = Field(default=Decimal("1"), gt=0)
    unit_price: Decimal = Field(..., ge=0)
    amount: Decimal = Field(..., ge=0)


class InvoiceData(BaseModel):
    """Structured fields extracted from an invoice or service receipt."""

    model_config = ConfigDict(str_strip_whitespace=True)

    invoice_number: str | None = None
    issue_date: str | None = None
    due_date: str | None = None
    vendor: str | None = None
    customer: str | None = None
    currency: str = Field(default="USD", min_length=3, max_length=3)
    subtotal: Decimal | None = Field(default=None, ge=0)
    tax: Decimal | None = Field(default=None, ge=0)
    total: Decimal | None = Field(default=None, ge=0)
    line_items: list[LineItem] = Field(default_factory=list)


class ContactRecord(BaseModel):
    """Single normalized contact entry extracted from a list or directory."""

    model_config = ConfigDict(str_strip_whitespace=True)

    full_name: str | None = None
    company: str | None = None
    role: str | None = None
    email: str | None = None
    phone: str | None = None


class ContactsData(BaseModel):
    contacts: list[ContactRecord] = Field(default_factory=list)


class ExtractionPayload(BaseModel):
    """Discriminated union-like envelope stored as JSON for each parsed document."""

    document_type: ResolvedDocumentType
    strategy: ExtractionStrategy
    warnings: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)
    invoice: InvoiceData | None = None
    contacts: ContactsData | None = None


class DocumentResponse(BaseModel):
    """Public API representation of a persisted parsed document."""

    id: str
    filename: str
    content_type: str
    char_count: int
    page_count: int
    created_at: datetime
    extraction: ExtractionPayload


class DocumentSummary(BaseModel):
    """Lightweight row returned by the listing endpoint (omits full line-item arrays)."""

    id: str
    filename: str
    document_type: ResolvedDocumentType
    strategy: ExtractionStrategy
    confidence: float
    item_count: int
    created_at: datetime


class TextParseRequest(BaseModel):
    """Request body for parsing raw pasted text without uploading a file."""

    filename: str = Field(default="pasted-document.txt", min_length=1, max_length=200)
    text: str = Field(..., min_length=1, max_length=200_000)
    document_type: DocumentType = DocumentType.AUTO
    use_llm: bool = True


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    version: str
    llm_configured: bool
    stored_documents: int
