from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import extraction, vision_review
from app.config import settings
from app.main import app
from app.models import Invoice, ValidationResult

client = TestClient(app)

ROOT = Path(__file__).resolve().parent.parent
SAMPLE_PDF = ROOT / "data" / "invoices" / "INV-2026-0101.pdf"

HEADER_FIELDS = {
    "invoice_number": "INV-2026-0101",
    "vendor_name": "Northbridge Office Supplies Ltd",
    "invoice_date": "2026-11-18",
    "due_date": "2026-12-18",
    "currency": "GBP",
    "po_number": "PO-2026-001",
    "subtotal": "1050.00",
    "tax_amount": "210.00",
    "total": "1260.00",
}

INVOICE_PAYLOAD = {
    **HEADER_FIELDS,
    "line_items": [
        {"description": "Ergonomic office chair", "quantity": "2", "unit_price": "210.00", "tax_rate": "0.20"}
    ],
}


def _validation(needs_review: bool) -> ValidationResult:
    return ValidationResult(
        invoice_number="INV-2026-0101",
        vendor_name="Northbridge Office Supplies Ltd",
        passed=not needs_review,
        needs_review=needs_review,
        blocking_count=0,
        warning_count=1 if needs_review else 0,
        exceptions=[],
    )


def _vision_body(payload: dict | str) -> dict:
    return {"choices": [{"message": {"content": json.dumps(payload) if isinstance(payload, dict) else payload}}]}


def test_decide_vision_review_disabled_by_default() -> None:
    decision = vision_review.decide_vision_review(
        _validation(needs_review=True),
        ocr_text="short",
        force=True,
        enabled=False,
    )
    assert decision.should_review is False
    assert decision.reasons == ["vision_review_disabled"]


def test_decide_vision_review_clean_invoice_is_not_triggered() -> None:
    decision = vision_review.decide_vision_review(
        _validation(needs_review=False),
        ocr_text="x" * 300,
        enabled=True,
    )
    assert decision.should_review is False
    assert decision.reasons == []


def test_decide_vision_review_validation_flags_trigger_review() -> None:
    decision = vision_review.decide_vision_review(
        _validation(needs_review=True),
        ocr_text="x" * 300,
        enabled=True,
    )
    assert decision.should_review is True
    assert decision.reasons == ["validation_needs_review"]


def test_decide_vision_review_force_trigger() -> None:
    decision = vision_review.decide_vision_review(
        _validation(needs_review=False),
        ocr_text="x" * 300,
        force=True,
        enabled=True,
    )
    assert decision.should_review is True
    assert decision.reasons == ["forced"]


def test_decide_vision_review_short_ocr_triggers_review() -> None:
    decision = vision_review.decide_vision_review(
        _validation(needs_review=False),
        ocr_text="too short",
        enabled=True,
    )
    assert decision.should_review is True
    assert decision.reasons == ["ocr_text_short"]


def test_vision_review_matches_normalized_fields(monkeypatch: pytest.MonkeyPatch) -> None:
    invoice = Invoice.model_validate(INVOICE_PAYLOAD)
    captured: dict[str, object] = {}

    def fake_post(payload: dict, headers: dict, url: str) -> dict:
        captured["payload"] = payload
        return _vision_body(
            {
                **HEADER_FIELDS,
                "vendor_name": "  northbridge   office supplies ltd ",
                "currency": "gbp",
                "subtotal": "£1,050.0",
                "tax_amount": "210",
                "total": 1260,
            }
        )

    monkeypatch.setattr(
        vision_review,
        "settings",
        replace(settings, deepseek_api_key="test-key"),
    )
    monkeypatch.setattr(vision_review, "render_pdf_pages", lambda pdf_bytes, dpi: [b"page-image"])
    monkeypatch.setattr(vision_review, "post_chat_completion", fake_post)

    result = vision_review.review_invoice_with_vision(b"%PDF-fake", invoice)

    assert result.status == "match"
    assert result.mismatches == []
    assert result.image_count == 1
    assert result.reviewed_fields == list(vision_review.VISION_FIELDS)
    payload = captured["payload"]
    assert isinstance(payload, dict)
    assert payload["model"] == settings.vision_model
    content = payload["messages"][0]["content"]
    assert content[0]["type"] == "text"
    assert content[1]["type"] == "image_url"
    assert content[1]["image_url"]["url"].startswith("data:image/png;base64,")


def test_vision_review_reports_mismatches(monkeypatch: pytest.MonkeyPatch) -> None:
    invoice = Invoice.model_validate(INVOICE_PAYLOAD)
    mismatch = {
        **HEADER_FIELDS,
        "vendor_name": "Another Vendor Ltd",
        "total": "999.00",
    }
    monkeypatch.setattr(
        vision_review,
        "settings",
        replace(settings, deepseek_api_key="test-key"),
    )
    monkeypatch.setattr(vision_review, "render_pdf_pages", lambda pdf_bytes, dpi: [b"page-image"])
    monkeypatch.setattr(
        vision_review,
        "post_chat_completion",
        lambda payload, headers, url: _vision_body(mismatch),
    )

    result = vision_review.review_invoice_with_vision(b"%PDF-fake", invoice)

    assert result.status == "mismatch"
    by_field = {item.field: item for item in result.mismatches}
    assert by_field["vendor_name"].extracted == "Northbridge Office Supplies Ltd"
    assert by_field["vendor_name"].from_image == "Another Vendor Ltd"
    assert by_field["total"].extracted == "1260.00"
    assert by_field["total"].from_image == "999.00"


def _patch_primary_extraction(monkeypatch: pytest.MonkeyPatch, *, needs_review: bool) -> None:
    payload = dict(INVOICE_PAYLOAD)
    if needs_review:
        payload["subtotal"] = "999.00"
        payload["total"] = "1290.00"

    monkeypatch.setattr(extraction, "ocr_pdf", lambda pdf_bytes: "x" * 300)
    monkeypatch.setattr(extraction, "call_deepseek", lambda ocr_text: json.dumps(payload))


def test_vision_review_endpoint_force_triggers_and_matches(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_primary_extraction(monkeypatch, needs_review=False)
    monkeypatch.setattr(
        vision_review,
        "settings",
        replace(settings, vision_review_enabled=True, deepseek_api_key="test-key"),
    )
    monkeypatch.setattr(vision_review, "render_pdf_pages", lambda pdf_bytes, dpi: [b"page-image"])
    monkeypatch.setattr(
        vision_review,
        "post_chat_completion",
        lambda payload, headers, url: _vision_body(HEADER_FIELDS),
    )

    response = client.post(
        "/api/invoices/vision-review?force=true",
        files={"file": ("INV-2026-0101.pdf", SAMPLE_PDF.read_bytes(), "application/pdf")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["triggered"] is True
    assert "forced" in body["trigger_reasons"]
    assert body["vision_review"]["status"] == "match"
    assert body["invoice"]["invoice_number"] == "INV-2026-0101"


def test_vision_review_endpoint_skips_when_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_primary_extraction(monkeypatch, needs_review=False)
    monkeypatch.setattr(
        vision_review,
        "settings",
        replace(settings, vision_review_enabled=False),
    )
    called = {"vision": False}

    def fail_if_called(*args, **kwargs):
        called["vision"] = True
        raise AssertionError("vision API must not be called while disabled")

    monkeypatch.setattr(vision_review, "post_chat_completion", fail_if_called)

    response = client.post(
        "/api/invoices/vision-review?force=true",
        files={"file": ("INV-2026-0101.pdf", SAMPLE_PDF.read_bytes(), "application/pdf")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["triggered"] is False
    assert body["trigger_reasons"] == ["vision_review_disabled"]
    assert body["vision_review"] is None
    assert called["vision"] is False


def test_vision_review_endpoint_rejects_non_pdf() -> None:
    response = client.post(
        "/api/invoices/vision-review",
        files={"file": ("notes.txt", b"not an invoice", "text/plain")},
    )
    assert response.status_code == 415


def test_vision_review_currency_conflict_flag_reports_mismatch() -> None:
    invoice = Invoice.model_validate(INVOICE_PAYLOAD)
    mismatches = vision_review._compare_fields(
        invoice, {**HEADER_FIELDS, "currency_conflict": True}
    )
    assert any(item.field == "currency" for item in mismatches)


def test_vision_review_endpoint_handles_signaling_nan(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_primary_extraction(monkeypatch, needs_review=False)
    monkeypatch.setattr(
        vision_review,
        "settings",
        replace(settings, vision_review_enabled=True, deepseek_api_key="test-key"),
    )
    monkeypatch.setattr(vision_review, "render_pdf_pages", lambda pdf_bytes, dpi: [b"page-image"])
    monkeypatch.setattr(
        vision_review,
        "post_chat_completion",
        lambda payload, headers, url: _vision_body({**HEADER_FIELDS, "total": "sNaN"}),
    )
    response = client.post(
        "/api/invoices/vision-review?force=true",
        files={"file": ("INV-2026-0101.pdf", SAMPLE_PDF.read_bytes(), "application/pdf")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["vision_review"]["status"] == "mismatch"
