"""FastAPI application factory with explicit domain error mapping."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse

from docparse import __version__
from docparse.api.routes import documents, health
from docparse.core.config import Settings, load_settings
from docparse.core.errors import DocParseError
from docparse.repositories.document_repo import DocumentRepository
from docparse.services.pipeline import DocumentPipeline

_STATIC_INDEX = Path(__file__).parent / "static" / "index.html"


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build a configured FastAPI instance (inject custom Settings in tests)."""
    resolved = settings or load_settings()
    repository = DocumentRepository(resolved.db_path)
    pipeline = DocumentPipeline(resolved, repository)

    app = FastAPI(
        title="DocParse API",
        version=__version__,
        description=(
            "Turn PDF, TXT, and Markdown invoices or contact sheets into "
            "validated JSON, styled Excel (.xlsx), and CSV exports."
        ),
    )
    app.state.settings = resolved
    app.state.repository = repository
    app.state.pipeline = pipeline

    @app.exception_handler(DocParseError)
    async def handle_domain_error(_request: Request, exc: DocParseError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": exc.code, "message": exc.message}},
        )

    @app.get("/", include_in_schema=False)
    def serve_demo() -> FileResponse:
        return FileResponse(_STATIC_INDEX)

    app.include_router(health.router, prefix="/api/v1")
    app.include_router(documents.router, prefix="/api/v1")
    return app


app = create_app()
