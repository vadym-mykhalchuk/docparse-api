"""Document upload, parsing, listing, deletion, and spreadsheet export routes."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status

from docparse.api.dependencies import get_pipeline, get_repository
from docparse.core.errors import DocumentNotFoundError
from docparse.domain.schemas import (
    DocumentResponse,
    DocumentSummary,
    DocumentType,
    TextParseRequest,
)
from docparse.repositories.document_repo import DocumentRepository
from docparse.services.exporter import export_csv_bytes, export_xlsx_bytes
from docparse.services.pipeline import DocumentPipeline

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("/parse", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def parse_uploaded_document(
    file: UploadFile = File(...),
    document_type: DocumentType = Form(DocumentType.AUTO),
    use_llm: bool = Form(True),
    pipeline: DocumentPipeline = Depends(get_pipeline),
) -> DocumentResponse:
    """Upload a PDF, TXT, MD, or CSV file and receive validated structured JSON."""
    content = await file.read()
    return pipeline.process_upload(
        filename=file.filename or "upload.txt",
        content=content,
        document_type=document_type,
        use_llm=use_llm,
    )


@router.post("/parse-text", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
def parse_raw_text(
    payload: TextParseRequest,
    pipeline: DocumentPipeline = Depends(get_pipeline),
) -> DocumentResponse:
    """Parse pasted text directly without multipart encoding."""
    return pipeline.process_text(
        filename=payload.filename,
        text=payload.text,
        document_type=payload.document_type,
        use_llm=payload.use_llm,
    )


@router.get("", response_model=list[DocumentSummary])
def list_documents(
    limit: int = Query(50, ge=1, le=200),
    repository: DocumentRepository = Depends(get_repository),
) -> list[DocumentSummary]:
    return repository.list_recent(limit=limit)


@router.get("/{document_id}", response_model=DocumentResponse)
def get_document(
    document_id: str,
    pipeline: DocumentPipeline = Depends(get_pipeline),
) -> DocumentResponse:
    return pipeline.get_document(document_id)


@router.get("/{document_id}/export")
def export_document(
    document_id: str,
    export_format: Literal["xlsx", "csv"] = Query("xlsx", alias="format"),
    pipeline: DocumentPipeline = Depends(get_pipeline),
) -> Response:
    """Download parsed fields as a styled Excel workbook or UTF-8-BOM CSV."""
    doc = pipeline.get_document(document_id)
    stem = Path(doc.filename).stem or doc.id

    if export_format == "xlsx":
        data = export_xlsx_bytes(doc)
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        filename = f"{stem}-parsed.xlsx"
    else:
        data = export_csv_bytes(doc)
        media_type = "text/csv; charset=utf-8"
        filename = f"{stem}-parsed.csv"

    return Response(
        content=data,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: str,
    repository: DocumentRepository = Depends(get_repository),
) -> Response:
    if not repository.delete(document_id):
        raise DocumentNotFoundError(document_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
