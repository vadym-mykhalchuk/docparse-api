"""SQLite repository for parsed documents with safe parameterized queries."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from docparse.domain.schemas import (
    DocumentResponse,
    DocumentSummary,
    ExtractionPayload,
    ExtractionStrategy,
    ResolvedDocumentType,
)

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    filename TEXT NOT NULL,
    content_type TEXT NOT NULL,
    document_type TEXT NOT NULL,
    strategy TEXT NOT NULL,
    confidence REAL NOT NULL,
    item_count INTEGER NOT NULL,
    char_count INTEGER NOT NULL,
    page_count INTEGER NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_documents_created_at
    ON documents (created_at DESC);
"""


def _count_items(payload: ExtractionPayload) -> int:
    if payload.document_type == ResolvedDocumentType.INVOICE and payload.invoice:
        return len(payload.invoice.line_items)
    if payload.document_type == ResolvedDocumentType.CONTACTS and payload.contacts:
        return len(payload.contacts.contacts)
    return 0


class DocumentRepository:
    """Persists extraction results without exposing sqlite3 details to services or routes."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self._db_path, timeout=10)
        conn.row_factory = sqlite3.Row
        # WAL avoids write/read lock contention when an upload runs alongside an export download.
        conn.execute("PRAGMA journal_mode=WAL;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(SCHEMA_SQL)

    def save(self, doc: DocumentResponse) -> DocumentResponse:
        item_count = _count_items(doc.extraction)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO documents (
                    id, filename, content_type, document_type, strategy,
                    confidence, item_count, char_count, page_count, payload_json, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    doc.id,
                    doc.filename,
                    doc.content_type,
                    doc.extraction.document_type.value,
                    doc.extraction.strategy.value,
                    doc.extraction.confidence,
                    item_count,
                    doc.char_count,
                    doc.page_count,
                    doc.extraction.model_dump_json(),
                    doc.created_at.isoformat(),
                ),
            )
        return doc

    def get(self, document_id: str) -> DocumentResponse | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM documents WHERE id = ?",
                (document_id,),
            ).fetchone()
        if row is None:
            return None
        return DocumentResponse(
            id=row["id"],
            filename=row["filename"],
            content_type=row["content_type"],
            char_count=row["char_count"],
            page_count=row["page_count"],
            created_at=datetime.fromisoformat(row["created_at"]),
            extraction=ExtractionPayload.model_validate(json.loads(row["payload_json"])),
        )

    def list_recent(self, limit: int = 50) -> list[DocumentSummary]:
        bounded_limit = max(1, min(limit, 200))
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, filename, document_type, strategy, confidence, item_count, created_at
                FROM documents
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (bounded_limit,),
            ).fetchall()
        return [
            DocumentSummary(
                id=row["id"],
                filename=row["filename"],
                document_type=ResolvedDocumentType(row["document_type"]),
                strategy=ExtractionStrategy(row["strategy"]),
                confidence=row["confidence"],
                item_count=row["item_count"],
                created_at=datetime.fromisoformat(row["created_at"]),
            )
            for row in rows
        ]

    def count(self) -> int:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS total FROM documents").fetchone()
        return int(row["total"]) if row else 0

    def delete(self, document_id: str) -> bool:
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM documents WHERE id = ?", (document_id,))
        return cursor.rowcount > 0
