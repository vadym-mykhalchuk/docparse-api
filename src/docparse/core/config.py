"""Environment-backed runtime settings for DocParse API."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Settings:
    """Immutable configuration snapshot read once at startup (or injected in tests)."""

    db_path: Path
    max_upload_bytes: int
    max_pdf_pages: int
    llm_base_url: str | None
    llm_api_key: str | None
    llm_model: str
    llm_timeout_seconds: float

    @property
    def llm_enabled(self) -> bool:
        """LLM extraction activates only when both endpoint URL and API key are present."""
        return bool(self.llm_base_url and self.llm_api_key)


def load_settings() -> Settings:
    """Build settings from process environment variables with safe local defaults."""
    max_upload_mb = float(os.getenv("DOCPARSE_MAX_UPLOAD_MB", "5"))
    base_url = os.getenv("DOCPARSE_LLM_BASE_URL", "").strip().rstrip("/") or None
    api_key = os.getenv("DOCPARSE_LLM_API_KEY", "").strip() or None

    return Settings(
        db_path=Path(os.getenv("DOCPARSE_DB_PATH", "data/docparse.sqlite")),
        max_upload_bytes=max(1, int(max_upload_mb * 1024 * 1024)),
        max_pdf_pages=max(1, int(os.getenv("DOCPARSE_MAX_PDF_PAGES", "25"))),
        llm_base_url=base_url,
        llm_api_key=api_key,
        llm_model=os.getenv("DOCPARSE_LLM_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini",
        llm_timeout_seconds=max(1.0, float(os.getenv("DOCPARSE_LLM_TIMEOUT_SECONDS", "20"))),
    )
