"""Pluggable OpenAI-compatible JSON extractor with strict Pydantic validation."""

from __future__ import annotations

import json
import logging

import httpx
from pydantic import ValidationError

from docparse.core.config import Settings
from docparse.domain.schemas import (
    ContactsData,
    DocumentType,
    ExtractionPayload,
    ExtractionStrategy,
    InvoiceData,
    ResolvedDocumentType,
)
from docparse.services.heuristic_extractor import detect_document_type

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = (
    "You extract structured data from business documents. "
    "Return strictly valid JSON matching the requested schema with no markdown fences. "
    "Use null when a field is absent instead of inventing values."
)

_INVOICE_INSTRUCTIONS = (
    'Schema: {"invoice_number": str|null, "issue_date": "YYYY-MM-DD"|null, '
    '"due_date": "YYYY-MM-DD"|null, "vendor": str|null, "customer": str|null, '
    '"currency": "USD|EUR|GBP|UAH", "subtotal": number|null, "tax": number|null, '
    '"total": number|null, "line_items": [{"description": str, "quantity": number, '
    '"unit_price": number, "amount": number}]}'
)

_CONTACTS_INSTRUCTIONS = (
    'Schema: {"contacts": [{"full_name": str|null, "company": str|null, '
    '"role": str|null, "email": str|null, "phone": str|null}]}'
)


def _strip_json_fences(raw: str) -> str:
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[-1]
        if cleaned.endswith("```"):
            cleaned = cleaned.rsplit("```", 1)[0]
    return cleaned.strip()


def extract_with_llm(
    text: str,
    requested: DocumentType,
    settings: Settings,
    *,
    client: httpx.Client | None = None,
) -> ExtractionPayload:
    """Call an OpenAI-compatible /chat/completions endpoint and validate the JSON result."""
    if not settings.llm_enabled:
        raise RuntimeError("LLM extraction requested without configured endpoint and API key.")

    doc_type = detect_document_type(text, requested)
    schema_hint = (
        _INVOICE_INSTRUCTIONS
        if doc_type == ResolvedDocumentType.INVOICE
        else _CONTACTS_INSTRUCTIONS
    )

    body = {
        "model": settings.llm_model,
        "temperature": 0,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": f"{schema_hint}\n\nDocument:\n{text[:15000]}"},
        ],
    }
    headers = {
        "Authorization": f"Bearer {settings.llm_api_key}",
        "Content-Type": "application/json",
    }
    url = f"{settings.llm_base_url}/chat/completions"

    if client is not None:
        response = client.post(
            url, json=body, headers=headers, timeout=settings.llm_timeout_seconds
        )
    else:
        with httpx.Client() as owned_client:
            response = owned_client.post(
                url,
                json=body,
                headers=headers,
                timeout=settings.llm_timeout_seconds,
            )

    response.raise_for_status()
    raw_content = response.json()["choices"][0]["message"]["content"]
    parsed_json = json.loads(_strip_json_fences(raw_content))

    try:
        if doc_type == ResolvedDocumentType.INVOICE:
            return ExtractionPayload(
                document_type=doc_type,
                strategy=ExtractionStrategy.LLM,
                confidence=0.9,
                invoice=InvoiceData.model_validate(parsed_json),
            )
        return ExtractionPayload(
            document_type=doc_type,
            strategy=ExtractionStrategy.LLM,
            confidence=0.9,
            contacts=ContactsData.model_validate(parsed_json),
        )
    except ValidationError:
        logger.warning("LLM output failed schema validation for %s", doc_type.value)
        raise
