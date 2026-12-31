from __future__ import annotations

import dataclasses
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


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("invoice_number", "INV-2026-0101\u0000\nX"),
        ("vendor_name", "Northbridge Office Supplies Ltd\r\nX"),
        ("vendor_name", "Northbridge\tOffice Supplies Ltd"),
        ("invoice_number", "INV-2026-0101\u2028X"),
        ("vendor_name", "Northbridge\u2029Office Supplies Ltd"),
    ],
)
def test_parse_extraction_rejects_control_characters(field: str, value: str) -> None:
    with pytest.raises(extraction.ExtractionParseError) as excinfo:
        extraction.parse_extraction(json.dumps({**MODEL_OUTPUT, field: value}))
    assert excinfo.value.status_code == 422
    assert "control characters" in str(excinfo.value)


def test_parse_extraction_rejects_control_characters_in_description() -> None:
    line = {**MODEL_OUTPUT["line_items"][0], "description": "Chair\u0000"}
    with pytest.raises(extraction.ExtractionParseError) as excinfo:
        extraction.parse_extraction(json.dumps({**MODEL_OUTPUT, "line_items": [line]}))
    assert excinfo.value.status_code == 422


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
def test_parse_extraction_rejects_oversized_text_fields(
    field: str, value: str
) -> None:
    with pytest.raises(extraction.ExtractionParseError) as excinfo:
        extraction.parse_extraction(json.dumps({**MODEL_OUTPUT, field: value}))
    assert excinfo.value.status_code == 422
    assert "maximum length" in str(excinfo.value)


def test_parse_extraction_rejects_oversized_line_description() -> None:
    line = {**MODEL_OUTPUT["line_items"][0], "description": "D" * 20000}
    with pytest.raises(extraction.ExtractionParseError) as excinfo:
        extraction.parse_extraction(json.dumps({**MODEL_OUTPUT, "line_items": [line]}))
    assert excinfo.value.status_code == 422


def test_parse_extraction_rejects_non_string_text_fields() -> None:
    payload = {**MODEL_OUTPUT, "vendor_name": {"unexpected": "object"}}
    with pytest.raises(extraction.ExtractionParseError) as excinfo:
        extraction.parse_extraction(json.dumps(payload))
    assert excinfo.value.status_code == 422


def test_extract_endpoint_maps_control_characters_to_422(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(extraction, "ocr_pdf", lambda pdf_bytes: "OCR text")
    monkeypatch.setattr(
        extraction,
        "call_deepseek",
        lambda ocr_text: json.dumps(
            {**MODEL_OUTPUT, "invoice_number": "INV-2026-0101\u0000\nX"}
        ),
    )
    response = client.post(
        "/api/invoices/extract",
        files={"file": ("INV-2026-0101.pdf", SAMPLE_PDF.read_bytes(), "application/pdf")},
    )
    assert response.status_code == 422
    assert "control characters" in response.json()["detail"]


def test_extract_endpoint_rejects_oversized_model_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(extraction, "ocr_pdf", lambda pdf_bytes: "OCR text")
    monkeypatch.setattr(
        extraction,
        "call_deepseek",
        lambda ocr_text: json.dumps({**MODEL_OUTPUT, "vendor_name": "V" * 20000}),
    )
    response = client.post(
        "/api/invoices/extract",
        files={"file": ("INV-2026-0101.pdf", SAMPLE_PDF.read_bytes(), "application/pdf")},
    )
    assert response.status_code == 422
    assert "maximum length" in response.json()["detail"]


def test_extract_endpoint_maps_nonfinite_model_output_to_502(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw = json.dumps({**MODEL_OUTPUT, "subtotal": "__TOKEN__"}).replace(
        '"__TOKEN__"', "NaN"
    )
    monkeypatch.setattr(extraction, "ocr_pdf", lambda pdf_bytes: "OCR text")
    monkeypatch.setattr(extraction, "call_deepseek", lambda ocr_text: raw)
    response = client.post(
        "/api/invoices/extract",
        files={"file": ("INV-2026-0101.pdf", SAMPLE_PDF.read_bytes(), "application/pdf")},
    )
    assert response.status_code == 502
    assert "did not match the invoice schema" in response.json()["detail"]


@pytest.mark.parametrize("separator", ["\u2028", "\u2029"])
def test_parse_extraction_rejects_unicode_line_separators(separator: str) -> None:
    line = {
        **MODEL_OUTPUT["line_items"][0],
        "description": f"line1{separator}line2",
    }
    with pytest.raises(extraction.ExtractionParseError) as excinfo:
        extraction.parse_extraction(json.dumps({**MODEL_OUTPUT, "line_items": [line]}))
    assert excinfo.value.status_code == 422


def test_parse_extraction_rejects_too_many_line_items() -> None:
    items = [dict(MODEL_OUTPUT["line_items"][0]) for _ in range(201)]
    with pytest.raises(extraction.ExtractionParseError) as excinfo:
        extraction.parse_extraction(
            json.dumps({**MODEL_OUTPUT, "line_items": items})
        )
    assert excinfo.value.status_code == 422
    assert "maximum count" in str(excinfo.value)


def test_extract_endpoint_rejects_too_many_model_line_items(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    items = [dict(MODEL_OUTPUT["line_items"][0]) for _ in range(201)]
    monkeypatch.setattr(extraction, "ocr_pdf", lambda pdf_bytes: "OCR text")
    monkeypatch.setattr(
        extraction,
        "call_deepseek",
        lambda ocr_text: json.dumps({**MODEL_OUTPUT, "line_items": items}),
    )
    response = client.post(
        "/api/invoices/extract",
        files={"file": ("INV-2026-0101.pdf", SAMPLE_PDF.read_bytes(), "application/pdf")},
    )
    assert response.status_code == 422


def _make_pdf(page_count: int) -> bytes:
    import pymupdf

    document = pymupdf.open()
    try:
        for index in range(page_count):
            page = document.new_page()
            page.insert_text((72, 72), f"Page {index + 1}")
        return document.tobytes()
    finally:
        document.close()


def _make_encrypted_pdf() -> bytes:
    import pymupdf

    document = pymupdf.open()
    try:
        page = document.new_page()
        page.insert_text((72, 72), "Synthetic encrypted invoice")
        return document.tobytes(
            encryption=pymupdf.PDF_ENCRYPT_AES_256,
            owner_pw="owner-secret",
            user_pw="user-secret",
        )
    finally:
        document.close()


def test_render_pdf_rejects_disguised_png_bytes() -> None:
    with pytest.raises(extraction.InvalidPdfError):
        extraction.render_pdf_pages(b"\x89PNG\r\n\x1a\n" + b"not a pdf")


def test_ocr_pdf_validates_pdf_before_tesseract_availability(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(extraction.shutil, "which", lambda name: None)
    with pytest.raises(extraction.InvalidPdfError):
        extraction.ocr_pdf(b"\x89PNG\r\n\x1a\n" + b"not a pdf")
    with pytest.raises(extraction.OcrUnavailableError):
        extraction.ocr_pdf(_make_pdf(1))


def test_render_pdf_pages_enforces_page_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        extraction,
        "settings",
        dataclasses.replace(extraction.settings, max_pdf_pages=2),
    )
    assert len(extraction.render_pdf_pages(_make_pdf(2), dpi=72)) == 2
    with pytest.raises(extraction.InvalidPdfError):
        extraction.render_pdf_pages(_make_pdf(3), dpi=72)


def test_render_pdf_pages_enforces_pixel_budget(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        extraction,
        "settings",
        dataclasses.replace(extraction.settings, max_pdf_render_pixels=1000),
    )
    with pytest.raises(extraction.InvalidPdfError):
        extraction.render_pdf_pages(_make_pdf(1), dpi=72)


def test_render_pdf_pages_rejects_encrypted_pdf() -> None:
    with pytest.raises(extraction.InvalidPdfError):
        extraction.render_pdf_pages(_make_encrypted_pdf())


def test_extract_endpoint_rejects_disguised_non_pdf(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        extraction,
        "call_deepseek",
        lambda ocr_text: pytest.fail("The model must not run for disguised non-PDF bytes"),
    )
    response = client.post(
        "/api/invoices/extract",
        files={
            "file": (
                "disguised.pdf",
                b"\x89PNG\r\n\x1a\n" + b"not a pdf",
                "application/pdf",
            )
        },
    )
    assert response.status_code == 422


def test_parse_extraction_accepts_labelled_negative_discount_line() -> None:
    payload = {
        **MODEL_OUTPUT,
        "line_items": [
            {
                "description": "Ergonomic office chair",
                "quantity": "2",
                "unit_price": "200.00",
                "tax_rate": "0.20",
            },
            {
                "description": "Loyalty discount",
                "quantity": "1",
                "unit_price": "-50.00",
                "tax_rate": "0.20",
            },
        ],
        "subtotal": "350.00",
        "tax_amount": "70.00",
        "total": "420.00",
    }
    invoice = extraction.parse_extraction(json.dumps(payload))
    assert invoice.line_items[1].unit_price == Decimal("-50.00")


def test_extract_endpoint_flags_currency_symbol_conflict(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        extraction,
        "ocr_pdf",
        lambda pdf_bytes: (
            "Currency: EUR\nProcess automation review $1,500.00\nTotal $2,499.00"
        ),
    )
    monkeypatch.setattr(
        extraction,
        "call_deepseek",
        lambda ocr_text: json.dumps({**MODEL_OUTPUT, "currency": "EUR"}),
    )
    response = client.post(
        "/api/invoices/extract",
        files={"file": ("INV-2026-0101.pdf", SAMPLE_PDF.read_bytes(), "application/pdf")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["currency_symbol_conflict"] is True

    validation = client.post("/api/validate", json=body)
    assert validation.status_code == 200
    validation_body = validation.json()
    assert validation_body["passed"] is False
    assert any(
        item["code"] == "CURRENCY_SYMBOL_CONFLICT"
        for item in validation_body["exceptions"]
    )


def test_extract_endpoint_does_not_flag_matching_currency_symbol(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        extraction,
        "ocr_pdf",
        lambda pdf_bytes: "Currency: GBP\nTotal £1,260.00",
    )
    monkeypatch.setattr(
        extraction,
        "call_deepseek",
        lambda ocr_text: json.dumps(MODEL_OUTPUT),
    )
    response = client.post(
        "/api/invoices/extract",
        files={"file": ("INV-2026-0101.pdf", SAMPLE_PDF.read_bytes(), "application/pdf")},
    )
    assert response.status_code == 200
    assert response.json()["currency_symbol_conflict"] is False


@pytest.mark.parametrize(
    ("ocr_text", "currency", "expected_conflict"),
    [
        ("PO-2026-001  Currency: GBP\nTOTAL EUR100.00", "GBP", True),
        ("TOTAL 100.00EUR", "GBP", True),
        ("TOTAL EUR 100.00", "GBP", True),
        ("TOTAL EURO 100.00", "GBP", True),
        ("TOTAL EUROS100.00", "GBP", True),
        ("TOTAL USD100.00", "GBP", True),
        ("TOTAL DOLLARS 100.00", "GBP", True),
        ("TOTAL US DOLLARS100.00", "GBP", True),
        ("TOTAL \uff25\uff35\uff32\uff11\uff10\uff10.\uff10\uff10", "GBP", True),
        ("Currency: GBP\nProject A$ revenue audit 2\nGBP 210.00", "GBP", False),
        ("Currency: GBP\n$210.00\nSubtotal £1,050.00", "GBP", True),
        ("Currency: EUR\nCHF 1,000.00", "EUR", True),
        ("Currency: EUR\n€1,000.00", "EUR", False),
        ("Currency: GBP\nGBP 210.00", "GBP", False),
    ],
)
def test_currency_conflict_uses_amount_context_and_detects_mixed_codes(
    ocr_text: str, currency: str, expected_conflict: bool
) -> None:
    assert (
        extraction._currency_symbol_conflict(ocr_text, currency)
        is expected_conflict
    )


@pytest.mark.parametrize(
    ("ocr_text", "expected"),
    [
        ("Invoice no. INV-R3-0410 total 1260.00\nInvoice no. INV-R3-0411 total 480.00", True),
        ("Invoice no. INV-R3-0412 total 1260.00\nInvoice no. INV-R3-0412 total 1260.00", False),
        ("Invoice no. INV-2026-0101 total 1260.00", False),
    ],
)
def test_multiple_invoice_identifier_detection(
    ocr_text: str, expected: bool
) -> None:
    assert extraction._multiple_invoice_identifiers(ocr_text) is expected


def test_extract_endpoint_flags_multiple_invoices(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        extraction,
        "ocr_pdf",
        lambda pdf_bytes: (
            "Invoice no. INV-R3-0410\nTOTAL 1,260.00\n"
            "Invoice no. INV-R3-0411\nTOTAL 480.00"
        ),
    )
    monkeypatch.setattr(
        extraction,
        "call_deepseek",
        lambda ocr_text: json.dumps(MODEL_OUTPUT),
    )
    response = client.post(
        "/api/invoices/extract",
        files={"file": ("two-invoices.pdf", SAMPLE_PDF.read_bytes(), "application/pdf")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["multiple_invoices_detected"] is True

    validation = client.post("/api/validate", json=body)
    assert validation.status_code == 200
    validation_body = validation.json()
    assert validation_body["passed"] is False
    assert any(
        item["code"] == "MULTIPLE_INVOICES_DETECTED"
        for item in validation_body["exceptions"]
    )


def test_detect_rotation_angle_parses_tesseract_osd(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Completed:
        returncode = 0
        stdout = "Page number: 0\nOrientation in degrees: 180\nRotate: 180\n"
        stderr = ""

    monkeypatch.setattr(extraction.shutil, "which", lambda name: "/usr/bin/tesseract")
    monkeypatch.setattr(
        extraction.subprocess, "run", lambda *args, **kwargs: Completed()
    )
    assert extraction._detect_rotation_angle(b"fake-png") == 180


def test_parse_extraction_rejects_bidi_control_in_description() -> None:
    line = {
        **MODEL_OUTPUT["line_items"][0],
        "description": "Consulting\u202e services",
    }
    with pytest.raises(extraction.ExtractionParseError) as excinfo:
        extraction.parse_extraction(json.dumps({**MODEL_OUTPUT, "line_items": [line]}))
    assert excinfo.value.status_code == 422
