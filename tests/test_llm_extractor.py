"""Unit tests for the OpenAI-compatible LLM extractor using MockTransport."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import httpx
import pytest

from docparse.core.config import Settings
from docparse.domain.schemas import DocumentType, ExtractionStrategy, ResolvedDocumentType
from docparse.repositories.document_repo import DocumentRepository
from docparse.services.llm_extractor import extract_with_llm
from docparse.services.pipeline import DocumentPipeline


def _llm_settings(tmp_path: Path) -> Settings:
    return Settings(
        db_path=tmp_path / "llm.sqlite",
        max_upload_bytes=1024 * 1024,
        max_pdf_pages=5,
        llm_base_url="https://llm.example/v1",
        llm_api_key="test-key",
        llm_model="test-model",
        llm_timeout_seconds=5.0,
    )


def test_llm_extractor_parses_fenced_json_response(tmp_path: Path) -> None:
    payload = {
        "invoice_number": "INV-LLM-7",
        "vendor": "Cloud Corp",
        "currency": "USD",
        "total": 250.0,
        "line_items": [
            {"description": "Audit", "quantity": 1, "unit_price": 250.0, "amount": 250.0}
        ],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer test-key"
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": f"```json\n{json.dumps(payload)}\n```"}}]},
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as mock_client:
        result = extract_with_llm(
            "Invoice text",
            DocumentType.INVOICE,
            _llm_settings(tmp_path),
            client=mock_client,
        )

    assert result.strategy == ExtractionStrategy.LLM
    assert result.document_type == ResolvedDocumentType.INVOICE
    assert result.invoice is not None
    assert result.invoice.total == Decimal("250.0")


def test_pipeline_falls_back_to_heuristic_when_llm_errors(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def boom(*_args: object, **_kwargs: object) -> object:
        raise httpx.ConnectTimeout("timeout")

    monkeypatch.setattr("docparse.services.pipeline.extract_with_llm", boom)
    settings = _llm_settings(tmp_path)
    pipeline = DocumentPipeline(settings, DocumentRepository(settings.db_path))

    doc = pipeline.process_text(
        "invoice.txt",
        "Invoice No: INV-FB-1\nSetup | 1 | 50.00 | 50.00\nTotal Due: $50.00",
    )

    assert doc.extraction.strategy == ExtractionStrategy.LLM_FALLBACK_HEURISTIC
    assert doc.extraction.invoice is not None
    assert doc.extraction.invoice.invoice_number == "INV-FB-1"
    assert any("LLM extraction failed" in w for w in doc.extraction.warnings)
