"""End-to-end API integration tests via FastAPI TestClient."""

from pathlib import Path

from fastapi.testclient import TestClient

SAMPLE_PDF = Path(__file__).resolve().parent.parent / "samples" / "sample_invoice.pdf"


def test_health_endpoint(client: TestClient) -> None:
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["llm_configured"] is False
    assert body["stored_documents"] == 0


def test_parse_text_list_export_and_delete_lifecycle(client: TestClient) -> None:
    res = client.post(
        "/api/v1/documents/parse-text",
        json={
            "filename": "contacts.txt",
            "document_type": "auto",
            "text": (
                "Olena Kovalenko | GreenGrid | Ops | olena@greengrid.example | +380501112233\n"
                "Marko Savchenko | RivneTech | CTO | marko@rivnetech.example | +380674445566"
            ),
        },
    )
    assert res.status_code == 201
    doc = res.json()
    doc_id = doc["id"]
    assert doc["extraction"]["document_type"] == "contacts"
    assert len(doc["extraction"]["contacts"]["contacts"]) == 2

    listing = client.get("/api/v1/documents")
    assert listing.status_code == 200
    assert listing.json()[0]["id"] == doc_id

    xlsx = client.get(f"/api/v1/documents/{doc_id}/export?format=xlsx")
    assert xlsx.status_code == 200
    assert xlsx.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert xlsx.content[:2] == b"PK"

    csv_res = client.get(f"/api/v1/documents/{doc_id}/export?format=csv")
    assert csv_res.status_code == 200
    assert "olena@greengrid.example" in csv_res.content.decode("utf-8-sig")

    delete_res = client.delete(f"/api/v1/documents/{doc_id}")
    assert delete_res.status_code == 204
    assert client.get(f"/api/v1/documents/{doc_id}").status_code == 404


def test_upload_pdf_invoice_succeeds(client: TestClient) -> None:
    with SAMPLE_PDF.open("rb") as fh:
        res = client.post(
            "/api/v1/documents/parse",
            files={"file": ("sample_invoice.pdf", fh, "application/pdf")},
            data={"document_type": "auto"},
        )
    assert res.status_code == 201
    invoice = res.json()["extraction"]["invoice"]
    assert invoice["invoice_number"] == "INV-2026-0891"
    assert invoice["total"] == "740.00"
    assert len(invoice["line_items"]) == 2


def test_rejects_unsupported_extension_and_empty_upload(client: TestClient) -> None:
    bad_ext = client.post(
        "/api/v1/documents/parse",
        files={"file": ("archive.exe", b"MZ", "application/octet-stream")},
    )
    assert bad_ext.status_code == 415
    assert bad_ext.json()["error"]["code"] == "unsupported_file"

    empty = client.post(
        "/api/v1/documents/parse",
        files={"file": ("blank.txt", b"   ", "text/plain")},
    )
    assert empty.status_code == 422
    assert empty.json()["error"]["code"] == "empty_document"
