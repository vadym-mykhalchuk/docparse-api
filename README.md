# DocParse API

![CI](https://github.com/vadym-mykhalchuk/docparse-api/actions/workflows/ci.yml/badge.svg)
![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi&logoColor=white)
![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)

REST API and lightweight web UI that turn invoices and contact sheets (`.pdf`, `.txt`, `.md`, `.csv`) into **schema-validated JSON**, **styled Excel (`.xlsx`)**, and **UTF-8-BOM CSV** exports.

Works **100% offline** out of the box with a deterministic heuristic extractor, and automatically switches to any **OpenAI-compatible LLM endpoint** when configured — falling back cleanly if the upstream API fails or returns invalid JSON.

## Screenshots

| Interactive Demo UI | OpenAPI / Swagger Docs |
|---|---|
| ![DocParse demo UI](docs/screenshots/demo-ui.png) | ![DocParse Swagger UI](docs/screenshots/swagger.png) |

<p align="center">
  <img src="docs/screenshots/excel-export.png" alt="DocParse generated Excel workbook with Summary and Line Items sheets" width="92%" />
  <br />
  <sub>Generated <code>.xlsx</code> export from <code>samples/sample_invoice.pdf</code> (<code>Summary</code> &amp; <code>Line Items</code> sheets)</sub>
</p>

## Architecture

```mermaid
flowchart LR
    Client["Client / Demo UI"] --> API["FastAPI routes (/api/v1)"]
    API --> Pipeline["DocumentPipeline"]
    Pipeline --> Loader["text_loader (PDF / TXT / MD)"]
    Pipeline --> Strategy{"LLM configured?"}
    Strategy -- "Yes" --> LLM["llm_extractor (JSON + Pydantic check)"]
    LLM -- "On error" --> Heuristic["heuristic_extractor"]
    Strategy -- "No" --> Heuristic
    Pipeline --> Repo["DocumentRepository (SQLite WAL)"]
    API --> Export["exporter (XLSX / UTF-8-BOM CSV)"]
```

## Key engineering decisions

- **Decimal for money, never floats:** avoids binary rounding drift when cross-checking line items against invoice totals.
- **Strict Pydantic v2 validation:** LLM outputs are parsed inside a schema boundary and rejected/fallen back rather than persisted partially.
- **Spreadsheet safety:** exported text cells neutralize leading `=`, `+`, `-`, `@` formula prefixes, and CSV uses `utf-8-sig` (BOM) so Excel renders Cyrillic text properly.
- **Zero-key local runs & tests:** deterministic offline mode keeps demos fast and CI free of flaky external API dependencies.
- **Layered boundaries:** `api/routes` → `services` → `repositories` with typed domain exceptions mapped to explicit HTTP codes (`404`, `413`, `415`, `422`).
- **Safe DOM rendering:** the built-in demo page populates table cells with `textContent` instead of `innerHTML` interpolation.

## Quickstart

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate

pip install -e ".[dev]"
uvicorn docparse.main:app --reload
```

Open:
- Demo UI: `http://127.0.0.1:8000/`
- Swagger UI: `http://127.0.0.1:8000/docs`

Or run with Docker:

```bash
docker build -t docparse-api .
docker run --rm -p 8000:8000 docparse-api
```

### Optional LLM mode

Copy `.env.example` to `.env` and set:

```env
DOCPARSE_LLM_BASE_URL=https://api.openai.com/v1
DOCPARSE_LLM_API_KEY=your-key
DOCPARSE_LLM_MODEL=gpt-4o-mini
```

## API endpoints

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/v1/health` | Liveness, version, LLM flag, stored count |
| `POST` | `/api/v1/documents/parse` | Upload PDF/TXT/MD/CSV and extract JSON |
| `POST` | `/api/v1/documents/parse-text` | Parse raw pasted text directly |
| `GET` | `/api/v1/documents` | List recent parsed documents |
| `GET` | `/api/v1/documents/{id}` | Fetch full structured payload |
| `GET` | `/api/v1/documents/{id}/export?format=xlsx\|csv` | Download spreadsheet export |
| `DELETE` | `/api/v1/documents/{id}` | Delete a stored document |

Example:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/documents/parse \
  -F "file=@samples/sample_invoice.pdf" \
  -F "document_type=auto"
```

## Quality gates

```bash
ruff check src tests
pytest
```

## Roadmap

- Optional OCR adapter (`pytesseract` / Vision API) for scanned image-only PDFs
- Batch upload endpoint returning a merged multi-sheet workbook
- Webhook callback for asynchronous parsing pipelines
