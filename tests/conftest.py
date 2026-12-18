"""Shared pytest fixtures creating isolated temporary SQLite databases."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from docparse.core.config import Settings
from docparse.main import create_app


@pytest.fixture()
def offline_settings(tmp_path: Path) -> Settings:
    return Settings(
        db_path=tmp_path / "test_docparse.sqlite",
        max_upload_bytes=1024 * 1024,
        max_pdf_pages=10,
        llm_base_url=None,
        llm_api_key=None,
        llm_model="gpt-4o-mini",
        llm_timeout_seconds=5.0,
    )


@pytest.fixture()
def client(offline_settings: Settings) -> TestClient:
    app = create_app(offline_settings)
    with TestClient(app) as test_client:
        yield test_client
