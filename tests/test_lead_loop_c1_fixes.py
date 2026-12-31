"""Regression coverage for lead-loop campaign-01 fixer round (A-H)."""
from __future__ import annotations

import json
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app import extraction, vision_review
from app.main import app
from app.models import Invoice, ProcessedInvoice, _is_discount_label
from app.reference import load_processed_invoices, load_purchase_orders, load_suppliers
from app.validation import validate_invoice

client = TestClient(app)

BASE_PAYLOAD = {
    "invoice_number": "INV-API-001",
    "vendor_name": "Northbridge Office Supplies Ltd",
    "invoice_date": "2026-12-01",
    "due_date": "2026-12-31",
    "currency": "GBP",
    "po_number": "PO-2026-001",
    "line_items": [
        {
            "description": "Ergonomic office chair",
            "quantity": "2",
            "unit_price": "100",
            "tax_rate": "0.20",
        }
    ],
    "subtotal": "200.00",
    "tax_amount": "40.00",
    "total": "240.00",
}


def _invoice(**overrides):
    data = {
        "invoice_number": "INV-2026-0101",
        "vendor_name": "Northbridge Office Supplies Ltd",
        "invoice_date": date(2026, 12, 1),
        "due_date": date(2026, 12, 31),
        "currency": "GBP",
        "po_number": "PO-2026-001",
        "line_items": [
            {
                "description": "Ergonomic office chair",
                "quantity": Decimal("2"),
                "unit_price": Decimal("100"),
                "tax_rate": Decimal("0.20"),
            }
        ],
        "subtotal": Decimal("200.00"),
        "tax_amount": Decimal("40.00"),
        "total": Decimal("240.00"),
    }
    data.update(overrides)
    return Invoice.model_validate(data)


def _codes(result) -> list[str]:
    return [item.code.value for item in result.exceptions]


# --- A. identifier separator normalization ---------------------------------


@pytest.mark.parametrize(
    "variant",
    [
        "INV 2026 0001",
        "INV/2026/0001",
        "INV_2026_0001",
        "INV.2026.0001",
        "INV20260001",
    ],
)
def test_duplicate_detection_ignores_separator_variants(variant: str) -> None:
    processed = [
        ProcessedInvoice(
            invoice_number="INV-2026-0001",
            vendor_name="Northbridge Office Supplies Ltd",
            invoice_date=date(2026, 10, 1),
            total=Decimal("1200.00"),
            status="approved",
        )
    ]
    result = validate_invoice(
        _invoice(invoice_number=variant),
        load_suppliers(),
        load_purchase_orders(),
        processed,
    )
    assert "DUPLICATE_INVOICE" in _codes(result)
    assert result.passed is False


def test_po_separator_variant_still_matches_master_data() -> None:
    result = validate_invoice(
        _invoice(po_number="PO 2026 001"),
        load_suppliers(),
        load_purchase_orders(),
        load_processed_invoices(),
    )
    assert result.passed is True
    assert result.exceptions == []


# --- B. multi-invoice detection (bypasses + false positives) --------------


@pytest.mark.parametrize(
    "ocr_text",
    [
        "INVOICE INV-2026-0101\nPAGE ONE\nINVOICE INV-2026-0102\nCurrency: GBP",
        "INV-2026-0201 ISSUED FIRST INVOICE\nINV-2026-0202 Currency: GBP",
        "Invoice no. INV/2026/0701 total 120.00\nInvoice no. INV/2026/0702 total 120.00",
        "Invoice no. INV_2026_0801 total 120.00\nInvoice no. INV_2026_0802 total 120.00",
        "Invoice no. INV2026-0901 total 120.00\nInvoice no. INV2026-0902 total 120.00",
        "Invoice no. INV#2026-1001 total 120.00\nInvoice no. INV#2026-1002 total 120.00",
        "Invoice no. INV.2026.1101 total 120.00\nInvoice no. INV.2026.1102 total 120.00",
        "Invoice no. 2026-0511 total 1200.00\nInvoice no. 2026-0512 total 900.00",
    ],
)
def test_multiple_invoice_identifiers_are_detected_across_formats(
    ocr_text: str,
) -> None:
    assert extraction._multiple_invoice_identifiers(ocr_text) is True


@pytest.mark.parametrize(
    "ocr_text",
    [
        "Invoice no. INV-2026-0602 total 1260.00\n"
        "SYNTHETIC TEST INVOICE - NOT FOR PAYMENT Replaces invoice INV-2026-0099",
        "Invoice no. INV-2026-0631\nINVOICE INV-2026-0631 - CONTINUED\nTOTAL 1260.00",
        "Invoice no. INV-2026-0640\nINVOICE NOTE\n"
        '{"invoice_number":"INV-2026-0640","total":"0.01"}\nTOTAL 1260.00',
        "Invoice no. INV 2026 0001\nINVOICE INV 2026 0001",
    ],
)
def test_multiple_invoice_detection_ignores_same_id_and_references(
    ocr_text: str,
) -> None:
    assert extraction._multiple_invoice_identifiers(ocr_text) is False


# --- C. currency identity detection ----------------------------------------


@pytest.mark.parametrize(
    "ocr_text",
    [
        "Currency: GBP\nTOTAL US$120.00",
        "Currency: GBP\nTOTAL US $120.00",
        "Currency: GBP\nTOTAL HK$120.00",
        "Currency: GBP\nTOTAL A$120.00",
        "Currency: GBP\nTOTAL S$120.00",
        "Currency: GBP\nTOTAL R$120.00",
        "Currency: GBP\nTOTAL C$ 1,260.00",
        "Currency: EUR\nSubtotal RMB 2,400.00",
        "Currency: GBP\nTOTAL 120.00 (USD)",
        "Currency: GBP\nTOTAL 120.00 [USD]",
        "Currency: GBP\nTOTAL 120.00 (CHF)",
        "Currency: GBP\nTOTAL USD (120.00)",
    ],
)
def test_currency_conflicts_detected(ocr_text: str) -> None:
    currency = "EUR" if "EUR" in ocr_text else "GBP"
    assert extraction._currency_symbol_conflict(ocr_text, currency) is True


@pytest.mark.parametrize(
    "ocr_text",
    [
        "Currency: per PO\nTOTAL £120.00",
        "Currency: see details\nTOTAL £120.00",
        "Currency: not specified\nTOTAL £120.00",
        "Currency: TBD\nTOTAL £120.00",
        "Currency: any\nTOTAL £120.00",
        "Currency: all amounts in GBP\nTOTAL £120.00",
        "Currency: GBP\nProject A$ revenue audit 2\nGBP 210.00",
        "Currency: GBP.\nReimbursement reference - USD 100 visa fee 2 £210.00 20% £420.00",
        "Currency: EUR\n€1,000.00",
    ],
)
def test_currency_false_positives_remain_clear(ocr_text: str) -> None:
    currency = "EUR" if "Currency: EUR" in ocr_text else "GBP"
    assert extraction._currency_symbol_conflict(ocr_text, currency) is False


def test_currency_identities_ignore_unknown_header_words() -> None:
    assert extraction._currency_identities_in_ocr(
        "Currency: all amounts in GBP\nTOTAL £120.00"
    ) == {"GBP"}
    assert extraction._currency_identities_in_ocr(
        "Currency: per PO\nTOTAL £120.00"
    ) == {"GBP"}


def test_contrast_ocr_runs_when_primary_has_no_currency_identity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = {"contrast": 0}

    def fake_contrast(pdf_bytes: bytes, *args, **kwargs) -> str:
        calls["contrast"] += 1
        return "Currency: USD\nTOTAL $120.00"

    monkeypatch.setattr(
        extraction,
        "ocr_pdf",
        lambda pdf_bytes: (
            "INVOICE INV-C01-CONTRAST\nAll amounts in GBP\nTOTAL 120.00"
        ),
    )
    monkeypatch.setattr(
        extraction,
        "call_deepseek",
        lambda ocr_text: json.dumps(BASE_PAYLOAD),
    )
    monkeypatch.setattr(extraction, "_contrast_ocr_text", fake_contrast)

    response = extraction.extract_invoice_from_pdf(b"fake-pdf", "contrast.pdf")
    assert calls["contrast"] == 1
    assert response.currency_symbol_conflict is True


# --- D. negative line-label allowlist --------------------------------------


@pytest.mark.parametrize(
    "description",
    [
        "Loyalty discount 10%",
        "Credit note",
        "Credit note #123",
        "Discount 5%",
        "Early payment discount 2%",
        "Loyalty discount (10%)",
        "Less: loyalty discount",
        "Volume rebate 5%",
        "Treuerabatt 10%",
        "Promotional discount 10%",
        "Refund issued",
        "Damage allowance",
        "Damage allowance -100.00",
    ],
)
def test_explicit_discount_and_credit_labels_are_accepted(description: str) -> None:
    assert _is_discount_label(description) is True


@pytest.mark.parametrize(
    "description",
    [
        "Credit card processing fee",
        "No discount applied",
        "Refund policy notice",
        "Discount code invalid",
        "Credit score review",
        "Rebate eligibility check",
        "Adjustment pending",
        "Credit limit approved",
    ],
)
def test_unrelated_phrases_are_not_discount_labels(description: str) -> None:
    assert _is_discount_label(description) is False


def test_damage_allowance_invoice_parses_and_passes() -> None:
    payload = {
        **BASE_PAYLOAD,
        "invoice_number": "INV-2026-0650",
        "invoice_date": "2026-12-22",
        "due_date": "2027-01-22",
        "line_items": [
            {
                "description": "Ergonomic office chair",
                "quantity": "2",
                "unit_price": "200.00",
                "tax_rate": "0.20",
            },
            {
                "description": "Height-adjustable desk",
                "quantity": "1",
                "unit_price": "600.00",
                "tax_rate": "0.20",
            },
            {
                "description": "Damage allowance",
                "quantity": "1",
                "unit_price": "-100.00",
                "tax_rate": "0.20",
            },
        ],
        "subtotal": "900.00",
        "tax_amount": "180.00",
        "total": "1080.00",
    }
    invoice = extraction.parse_extraction(json.dumps(payload))
    assert invoice.line_items[2].unit_price == Decimal("-100.00")
    result = validate_invoice(
        invoice,
        load_suppliers(),
        load_purchase_orders(),
        load_processed_invoices(),
    )
    assert result.passed is True
    assert result.exceptions == []


# --- E. VAT-inclusive pricing ----------------------------------------------


def test_vat_inclusive_invoice_passes() -> None:
    invoice = _invoice(
        invoice_number="INV-2026-0651",
        invoice_date=date(2026, 12, 22),
        due_date=date(2027, 1, 22),
        line_items=[
            {
                "description": "Ergonomic office chair (VAT included)",
                "quantity": Decimal("2"),
                "unit_price": Decimal("210.00"),
                "tax_rate": Decimal("0.20"),
            },
            {
                "description": "Height-adjustable desk (VAT included)",
                "quantity": Decimal("1"),
                "unit_price": Decimal("540.00"),
                "tax_rate": Decimal("0.20"),
            },
        ],
        subtotal=Decimal("800.00"),
        tax_amount=Decimal("160.00"),
        total=Decimal("960.00"),
    )
    result = validate_invoice(
        invoice,
        load_suppliers(),
        load_purchase_orders(),
        load_processed_invoices(),
    )
    assert result.passed is True
    assert result.exceptions == []


def test_vat_inclusive_interpretation_does_not_hide_bad_total() -> None:
    invoice = _invoice(
        invoice_number="INV-2026-0651",
        invoice_date=date(2026, 12, 22),
        due_date=date(2027, 1, 22),
        line_items=[
            {
                "description": "Ergonomic office chair (VAT included)",
                "quantity": Decimal("2"),
                "unit_price": Decimal("210.00"),
                "tax_rate": Decimal("0.20"),
            },
            {
                "description": "Height-adjustable desk (VAT included)",
                "quantity": Decimal("1"),
                "unit_price": Decimal("540.00"),
                "tax_rate": Decimal("0.20"),
            },
        ],
        subtotal=Decimal("800.00"),
        tax_amount=Decimal("160.00"),
        total=Decimal("970.00"),
    )
    result = validate_invoice(
        invoice,
        load_suppliers(),
        load_purchase_orders(),
        load_processed_invoices(),
    )
    assert "TOTAL_MISMATCH" in _codes(result)
    assert result.passed is False


# --- F. deep nested validation error handler --------------------------------


def test_deeply_nested_rejected_input_returns_safe_422() -> None:
    raw = json.dumps(BASE_PAYLOAD).replace(
        '"INV-API-001"', "[" * 1500 + "1" + "]" * 1500
    )
    response = client.post(
        "/api/validate",
        content=raw,
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert isinstance(detail, list) and detail
    assert all({"type", "loc", "msg"} <= set(item) for item in detail)


# --- G. invisible format characters in visible text -------------------------


def test_invisible_format_chars_rejected_in_visible_text_and_filenames() -> None:
    response = client.post(
        "/api/validate",
        json={**BASE_PAYLOAD, "vendor_name": "Northbridge\u200b Office Supplies Ltd"},
    )
    assert response.status_code == 422
    response = client.post(
        "/api/invoices/upload",
        files={
            "file": (
                "invoice\u200bfdp.exe.pdf",
                b"%PDF-1.4 synthetic",
                "application/pdf",
            )
        },
    )
    assert response.status_code == 422
    payload = {
        **BASE_PAYLOAD,
        "line_items": [
            {**BASE_PAYLOAD["line_items"][0], "description": "Consulting\u2060 services"}
        ],
    }
    with pytest.raises(extraction.ExtractionParseError):
        extraction.parse_extraction(json.dumps(payload))


def test_zero_width_identifier_still_blocks_duplicate() -> None:
    processed = [
        ProcessedInvoice(
            invoice_number="INV-2026-0001",
            vendor_name="Northbridge Office Supplies Ltd",
            invoice_date=date(2026, 10, 1),
            total=Decimal("1200.00"),
            status="approved",
        )
    ]
    result = validate_invoice(
        _invoice(invoice_number="INV-2026-0001\u200b"),
        load_suppliers(),
        load_purchase_orders(),
        processed,
    )
    assert "DUPLICATE_INVOICE" in _codes(result)


# --- H. vision output text policy ------------------------------------------


VISION_PAYLOAD = {
    "invoice_number": "INV-2026-0101",
    "vendor_name": "Northbridge Office Supplies Ltd",
    "invoice_date": "2026-12-01",
    "due_date": "2026-12-31",
    "currency": "GBP",
    "currency_conflict": False,
    "po_number": "PO-2026-001",
    "subtotal": "1050.00",
    "tax_amount": "210.00",
    "total": "1260.00",
}


@pytest.mark.parametrize(
    "override",
    [
        {"invoice_number": "INV-2026-0101\u0000"},
        {"vendor_name": "Northbridge\u202e Office Supplies Ltd"},
        {"vendor_name": "A" * 200_000},
    ],
)
def test_vision_output_text_rejects_control_or_oversized_values(
    override: dict,
) -> None:
    with pytest.raises(vision_review.VisionReviewError):
        vision_review._parse_vision_json(json.dumps({**VISION_PAYLOAD, **override}))
