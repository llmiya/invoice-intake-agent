from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import extraction
from app.main import app

client = TestClient(app)

ROOT = Path(__file__).resolve().parent.parent
SAMPLE_PDF = ROOT / "data" / "invoices" / "INV-2026-0101.pdf"

MODEL_OUTPUT = {
    "invoice_number": "INV-2026-0101",
    "vendor_name": "Northbridge Office Supplies Ltd",
    "vendor_address": "18 Copper Street, Manchester M1 2AB, United Kingdom",
    "customer_name": "Meridian Retail Ltd",
    "invoice_date": "2026-11-18",
    "due_date": "2026-12-18",
    "currency": "GBP",
    "po_number": "PO-2026-001",
    "line_items": [
        {"description": "Ergonomic office chair", "quantity": "2", "unit_price": "210.00", "tax_rate": "0.20"},
        {"description": "Height-adjustable desk", "quantity": "1", "unit_price": "540.00", "tax_rate": "0.20"},
        {"description": "Monitor arm", "quantity": "2", "unit_price": "45.00", "tax_rate": "0.20"},
    ],
    "subtotal": "1050.00",
    "tax_amount": "210.00",
    "total": "1260.00",
}


def test_parse_extraction_returns_validated_invoice() -> None:
    invoice = extraction.parse_extraction(json.dumps(MODEL_OUTPUT))

    assert invoice.invoice_number == "INV-2026-0101"
    assert invoice.vendor_name == "Northbridge Office Supplies Ltd"
    assert invoice.invoice_date.isoformat() == "2026-11-18"
    assert invoice.currency.value == "GBP"
    assert invoice.total == Decimal("1260.00")
    assert len(invoice.line_items) == 3
    assert invoice.line_items[0].tax_rate == Decimal("0.20")


def test_parse_extraction_normalizes_fenced_and_messy_output() -> None:
    messy = {
        **MODEL_OUTPUT,
        "currency": "gbp",
        "invoice_date": "18 November 2026",
        "po_number": "",
        "subtotal": "£1,050.00",
        "tax_amount": "£210.00",
        "total": "£1,260.00",
        "line_items": [
            {"description": "Ergonomic office chair", "quantity": "2", "unit_price": "£210.00", "tax_rate": "20%"}
        ],
    }
    raw = "```json\n" + json.dumps(messy) + "\n```"
    invoice = extraction.parse_extraction(raw)

    assert invoice.currency.value == "GBP"
    assert invoice.invoice_date.isoformat() == "2026-11-18"
    assert invoice.po_number is None
    assert invoice.subtotal == Decimal("1050.00")
    assert invoice.line_items[0].unit_price == Decimal("210.00")
    assert invoice.line_items[0].tax_rate == Decimal("0.20")


def test_parse_extraction_rejects_invalid_json() -> None:
    with pytest.raises(extraction.ExtractionParseError):
        extraction.parse_extraction("not json at all")


def test_parse_extraction_rejects_missing_required_fields() -> None:
    payload = dict(MODEL_OUTPUT)
    payload.pop("total")
    with pytest.raises(extraction.ExtractionParseError):
        extraction.parse_extraction(json.dumps(payload))


def test_render_pdf_rejects_non_pdf_bytes() -> None:
    with pytest.raises(extraction.InvalidPdfError):
        extraction.render_pdf_pages(b"this is not a pdf")


def test_extract_endpoint_returns_fields(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, str] = {}

    def fake_ocr(pdf_bytes: bytes) -> str:
        captured["pdf"] = pdf_bytes[:5].decode("latin-1")
        return "INVOICE INV-2026-0101 Northbridge Office Supplies Ltd"

    def fake_llm(ocr_text: str) -> str:
        captured["ocr_text"] = ocr_text
        return json.dumps(MODEL_OUTPUT)

    monkeypatch.setattr(extraction, "ocr_pdf", fake_ocr)
    monkeypatch.setattr(extraction, "call_deepseek", fake_llm)

    response = client.post(
        "/api/invoices/extract",
        files={"file": ("INV-2026-0101.pdf", SAMPLE_PDF.read_bytes(), "application/pdf")},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["invoice_number"] == "INV-2026-0101"
    assert body["vendor_name"] == "Northbridge Office Supplies Ltd"
    assert body["invoice_date"] == "2026-11-18"
    assert body["currency"] == "GBP"
    assert body["po_number"] == "PO-2026-001"
    assert body["tax_amount"] == "210.00"
    assert body["total"] == "1260.00"
    assert len(body["line_items"]) == 3
    assert body["filename"] == "INV-2026-0101.pdf"
    # Both mocked steps were reached with the uploaded PDF and OCR text.
    assert captured["pdf"].startswith("%PDF-")
    assert "Northbridge" in captured["ocr_text"]


def test_extract_endpoint_rejects_non_pdf(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        extraction,
        "ocr_pdf",
        lambda pdf_bytes: pytest.fail("OCR must not run for non-PDF uploads"),
    )
    response = client.post(
        "/api/invoices/extract",
        files={"file": ("notes.txt", b"not an invoice", "text/plain")},
    )
    assert response.status_code == 415


def test_extract_endpoint_maps_provider_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    def failing_llm(ocr_text: str) -> str:
        raise extraction.LlmError("The model provider returned HTTP 401.")

    monkeypatch.setattr(extraction, "ocr_pdf", lambda pdf_bytes: "OCR text")
    monkeypatch.setattr(extraction, "call_deepseek", failing_llm)

    response = client.post(
        "/api/invoices/extract",
        files={"file": ("INV-2026-0101.pdf", SAMPLE_PDF.read_bytes(), "application/pdf")},
    )
    assert response.status_code == 502
    assert response.json()["detail"] == "The model provider returned HTTP 401."


def test_extract_endpoint_maps_invalid_pdf(monkeypatch: pytest.MonkeyPatch) -> None:
    def bad_pdf(pdf_bytes: bytes) -> str:
        raise extraction.InvalidPdfError("Could not read the PDF file.")

    monkeypatch.setattr(extraction, "ocr_pdf", bad_pdf)
    response = client.post(
        "/api/invoices/extract",
        files={"file": ("broken.pdf", b"%PDF-broken", "application/pdf")},
    )
    assert response.status_code == 422
