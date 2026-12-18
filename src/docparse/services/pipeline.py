"""Orchestrates document loading, extraction strategy selection, and persistence."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from uuid import uuid4

from docparse.core.config import Settings
from docparse.core.errors import DocumentNotFoundError
from docparse.domain.schemas import (
    DocumentResponse,
    DocumentType,
    ExtractionPayload,
    ExtractionStrategy,
)
from docparse.repositories.document_repo import DocumentRepository
from docparse.services.heuristic_extractor import extract_heuristic
from docparse.services.llm_extractor import extract_with_llm
from docparse.services.text_loader import LoadedDocument, load_document_bytes

logger = logging.getLogger(__name__)


class DocumentPipeline:
    """Application service coordinating text extraction, parsing, and storage."""

    def __init__(self, settings: Settings, repository: DocumentRepository) -> None:
        self._settings = settings
        self._repository = repository

    def process_upload(
        self,
        filename: str,
        content: bytes,
        *,
        document_type: DocumentType = DocumentType.AUTO,
        use_llm: bool = True,
    ) -> DocumentResponse:
        loaded = load_document_bytes(
            filename,
            content,
            max_upload_bytes=self._settings.max_upload_bytes,
            max_pdf_pages=self._settings.max_pdf_pages,
        )
        return self._extract_and_save(loaded, document_type=document_type, use_llm=use_llm)

    def process_text(
        self,
        filename: str,
        text: str,
        *,
        document_type: DocumentType = DocumentType.AUTO,
        use_llm: bool = True,
    ) -> DocumentResponse:
        loaded = load_document_bytes(
            filename,
            text.encode("utf-8"),
            max_upload_bytes=self._settings.max_upload_bytes,
            max_pdf_pages=self._settings.max_pdf_pages,
        )
        return self._extract_and_save(loaded, document_type=document_type, use_llm=use_llm)

    def _extract_and_save(
        self,
        loaded: LoadedDocument,
        *,
        document_type: DocumentType,
        use_llm: bool,
    ) -> DocumentResponse:
        extraction = self._run_extraction(loaded.text, document_type=document_type, use_llm=use_llm)
        doc = DocumentResponse(
            id=uuid4().hex[:12],
            filename=loaded.filename,
            content_type=loaded.content_type,
            char_count=len(loaded.text),
            page_count=loaded.page_count,
            created_at=datetime.now(UTC),
            extraction=extraction,
        )
        return self._repository.save(doc)

    def _run_extraction(
        self,
        text: str,
        *,
        document_type: DocumentType,
        use_llm: bool,
    ) -> ExtractionPayload:
        if use_llm and self._settings.llm_enabled:
            try:
                return extract_with_llm(text, document_type, self._settings)
            except Exception as exc:
                logger.warning("Falling back to heuristic parser after LLM error: %s", exc)
                fallback = extract_heuristic(text, document_type)
                return fallback.model_copy(
                    update={
                        "strategy": ExtractionStrategy.LLM_FALLBACK_HEURISTIC,
                        "warnings": [
                            f"LLM extraction failed ({type(exc).__name__}); "
                            "used heuristic fallback.",
                            *fallback.warnings,
                        ],
                    }
                )
        return extract_heuristic(text, document_type)

    def get_document(self, document_id: str) -> DocumentResponse:
        doc = self._repository.get(document_id)
        if doc is None:
            raise DocumentNotFoundError(document_id)
        return doc
