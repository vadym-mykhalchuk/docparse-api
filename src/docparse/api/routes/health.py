"""Liveness and runtime capability endpoint."""

from fastapi import APIRouter, Depends

from docparse import __version__
from docparse.api.dependencies import get_repository, get_settings
from docparse.core.config import Settings
from docparse.domain.schemas import HealthResponse
from docparse.repositories.document_repo import DocumentRepository

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health_check(
    settings: Settings = Depends(get_settings),
    repository: DocumentRepository = Depends(get_repository),
) -> HealthResponse:
    return HealthResponse(
        version=__version__,
        llm_configured=settings.llm_enabled,
        stored_documents=repository.count(),
    )
