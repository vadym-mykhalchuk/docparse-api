"""FastAPI dependency providers backed by application state."""

from fastapi import Request

from docparse.core.config import Settings
from docparse.repositories.document_repo import DocumentRepository
from docparse.services.pipeline import DocumentPipeline


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_repository(request: Request) -> DocumentRepository:
    return request.app.state.repository


def get_pipeline(request: Request) -> DocumentPipeline:
    return request.app.state.pipeline
