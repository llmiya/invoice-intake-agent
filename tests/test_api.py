import json

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)

VALID_INVOICE = {
    "invoice_number": "INV-API-001",
    "vendor_name": "Northbridge Office Supplies Ltd",
    "invoice_date": "2026-12-01",
    "due_date": "2026-12-31",
    "currency": "GBP",
    "po_number": "PO-2026-001",
    "line_items": [
        {"description": "Ergonomic office chair", "quantity": "2", "unit_price": "100", "tax_rate": "0.20"}
    ],
    "subtotal": "200.00",
    "tax_amount": "40.00",
    "total": "240.00",
}


def test_health() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_validate_endpoint_accepts_valid_invoice() -> None:
    response = client.post("/api/validate", json=VALID_INVOICE)
    assert response.status_code == 200
    payload = response.json()
    assert payload["passed"] is True
    assert payload["exceptions"] == []


def test_validate_endpoint_reports_amount_mismatch() -> None:
    invoice = {**VALID_INVOICE, "subtotal": "210.00", "total": "250.00"}
    response = client.post("/api/validate", json=invoice)
    assert response.status_code == 200
    payload = response.json()
    assert payload["passed"] is False
    assert any(item["code"] == "AMOUNT_MISMATCH" for item in payload["exceptions"])


def test_upload_rejects_unsupported_file_type() -> None:
    response = client.post(
        "/api/invoices/upload",
        files={"file": ("notes.txt", b"not an invoice", "text/plain")},
    )
    assert response.status_code == 415


def test_upload_accepts_pdf(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("app.main.UPLOAD_DIR", tmp_path)
    response = client.post(
        "/api/invoices/upload",
        files={"file": ("invoice.pdf", b"%PDF-1.4 synthetic test", "application/pdf")},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "uploaded"
    assert payload["size_bytes"] > 0
    assert list(tmp_path.iterdir())


@pytest.mark.parametrize("token", ["NaN", "Infinity", "-Infinity", "1e309"])
def test_validate_endpoint_rejects_raw_nonfinite_json_numbers(token: str) -> None:
    raw = json.dumps({**VALID_INVOICE, "subtotal": "__TOKEN__"}).replace(
        '"__TOKEN__"', token
    )
    response = client.post(
        "/api/validate",
        content=raw,
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert isinstance(detail, list) and detail


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("invoice_number", "I" * 129),
        ("vendor_name", "V" * 257),
        ("vendor_address", "A" * 513),
        ("customer_name", "C" * 257),
        ("po_number", "P" * 129),
    ],
)
def test_validate_endpoint_rejects_oversized_text(field: str, value: str) -> None:
    response = client.post("/api/validate", json={**VALID_INVOICE, field: value})
    assert response.status_code == 422


def test_validate_endpoint_rejects_oversized_line_description() -> None:
    invoice = {
        **VALID_INVOICE,
        "line_items": [
            {**VALID_INVOICE["line_items"][0], "description": "D" * 513}
        ],
    }
    assert client.post("/api/validate", json=invoice).status_code == 422


def test_validate_endpoint_rejects_control_characters_in_text() -> None:
    invoice = {**VALID_INVOICE, "invoice_number": "INV-API-001\nX"}
    assert client.post("/api/validate", json=invoice).status_code == 422
