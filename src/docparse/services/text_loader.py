"""Safe text loader for uploaded PDF, plain-text, and Markdown files."""

from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader

from docparse.core.errors import EmptyDocumentError, FileTooLargeError, UnsupportedFileError

ALLOWED_EXTENSIONS = {".pdf", ".txt", ".md", ".csv"}


@dataclass(frozen=True, slots=True)
class LoadedDocument:
    filename: str
    content_type: str
    text: str
    page_count: int


def _normalize_text(raw: str) -> str:
    # Unify Windows/legacy line endings so line-oriented regex rules behave consistently.
    return raw.replace("\r\n", "\n").replace("\r", "\n").strip()


def load_document_bytes(
    filename: str,
    content: bytes,
    *,
    max_upload_bytes: int,
    max_pdf_pages: int,
) -> LoadedDocument:
    """Validate upload constraints and extract normalized UTF-8 text."""
    safe_name = Path(filename or "document.txt").name
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_EXTENSIONS))
        raise UnsupportedFileError(f"Unsupported extension '{ext or 'none'}'. Allowed: {allowed}.")

    if len(content) > max_upload_bytes:
        limit_mb = max_upload_bytes / (1024 * 1024)
        raise FileTooLargeError(f"File exceeds maximum allowed size of {limit_mb:.1f} MB.")

    if not content:
        raise EmptyDocumentError("Uploaded file is empty.")

    if ext == ".pdf":
        text, page_count = _extract_pdf_text(content, max_pdf_pages=max_pdf_pages)
        content_type = "application/pdf"
    else:
        # utf-8-sig strips an optional BOM produced by Windows editors and Excel exports.
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = content.decode("latin-1")
        page_count = 1
        content_type = "text/markdown" if ext == ".md" else "text/plain"

    normalized = _normalize_text(text)
    if not normalized:
        raise EmptyDocumentError(
            "No readable text was found in the document. Scanned image-only PDFs require OCR."
        )

    return LoadedDocument(
        filename=safe_name,
        content_type=content_type,
        text=normalized,
        page_count=page_count,
    )


def _extract_pdf_text(content: bytes, *, max_pdf_pages: int) -> tuple[str, int]:
    try:
        reader = PdfReader(io.BytesIO(content))
    except Exception as exc:
        raise UnsupportedFileError(f"Could not parse PDF file: {exc}") from exc

    pages = reader.pages[:max_pdf_pages]
    chunks = [page.extract_text() or "" for page in pages]
    return "\n\n".join(chunks), len(pages)
