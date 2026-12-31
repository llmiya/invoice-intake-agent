"""Regression coverage for lead-loop campaign-02 fixer round (A-H)."""
from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import extraction, vision_review
from app.main import app
from app.models import Invoice, ProcessedInvoice, _is_discount_label
from app.reference import load_processed_invoices, load_purchase_orders, load_suppliers
from app.validation import validate_invoice

client = TestClient(app)
ROOT = Path(__file__).resolve().parent.parent

BASE_PAYLOAD = {
    "invoice_number": "INV-C02-TEST-001",
    "vendor_name": "Northbridge Office Supplies Ltd",
    "invoice_date": "2026-12-01",
    "due_date": "2026-12-31",
    "currency": "GBP",
    "po_number": "PO-2026-001",
    "line_items": [
        {
            "description": "Consulting services",
            "quantity": "1",
            "unit_price": "100.00",
            "tax_rate": "0.20",
        }
    ],
    "subtotal": "100.00",
    "tax_amount": "20.00",
    "total": "120.00",
}


def _invoice(**overrides):
    data = {
        "invoice_number": "INV-C02-TEST-001",
        "vendor_name": "Northbridge Office Supplies Ltd",
        "invoice_date": date(2026, 12, 1),
        "due_date": date(2026, 12, 31),
        "currency": "GBP",
        "po_number": "PO-2026-001",
        "line_items": [
            {
                "description": "Consulting services",
                "quantity": Decimal("1"),
                "unit_price": Decimal("100.00"),
                "tax_rate": Decimal("0.20"),
            }
        ],
        "subtotal": Decimal("100.00"),
        "tax_amount": Decimal("20.00"),
        "total": Decimal("120.00"),
    }
    data.update(overrides)
    return Invoice.model_validate(data)


def _codes(result) -> list[str]:
    return [item.code.value for item in result.exceptions]


# --- A. multi-invoice detection --------------------------------------------


def test_clean_baseline_ocr_fixture_has_no_false_positives() -> None:
    fixture = json.loads(
        (ROOT / "tests" / "fixtures" / "clean_baseline_ocr.json").read_text(
            encoding="utf-8"
        )
    )
    assert len(fixture["invoices"]) == 20
    for row in fixture["invoices"]:
        text = row["ocr_text"]
        assert extraction._multiple_invoice_identifiers(text) is False, row["invoice_id"]
        assert (
            extraction._currency_symbol_conflict(text, row["currency"]) is False
        ), row["invoice_id"]


@pytest.mark.parametrize(
    "ocr_text",
    [
        "Invoice no. INV-C02-0101 total 120.00\n"
        "Please quote the invoice number with your payment.",
        "Invoice # of items: 3\nInvoice no. INV-C02-0101 total 120.00",
        "Invoice no. INV-C02-0101 total 120.00\n"
        "Invoice number and date: see above",
        "Invoice no. INV-C02-0101 total 120.00\n"
        "Credit note for INV-C02-0099",
        "Invoice no. INV-C02-0101 total 120.00\n"
        "See invoice INV-C02-0099",
        "Invoice no. INV-C02-0101 total 120.00\n"
        "Referencing invoice INV-C02-0099",
        "Invoice no. INV-C02-0101 total 120.00\n"
        "Payment of invoice INV-C02-0099",
        "Invoice no. INV-C02-0101 total 120.00\n"
        "This invoice corrects invoice INV-C02-0099",
        "Invoice no. INV-C02-0101 total 120.00\n"
        "For details see INV-C02-0099",
        "Invoice no. INV-C02-0101 total 120.00\n"
        "Please check invoice INV-C02-0099",
        "Invoice no. INV-C02-0101 total 120.00\n"
        "Replaces invoice\nINV-C02-0099",
        "Invoice no. INV-C02-0101 total 120.00\n"
        "INTERNAL PROCESSING NOTE: This statement includes activity from "
        "invoice INV-C02-0099. See invoice INV-C02-0099 for details.",
        "Invoice No. 2026-0201\n"
        "Please quote INV-2026-0201 with your payment.",
    ],
)
def test_multi_invoice_false_positive_cases_are_not_flagged(ocr_text: str) -> None:
    assert extraction._multiple_invoice_identifiers(ocr_text) is False


@pytest.mark.parametrize(
    "keyword",
    [
        "Previous invoice",
        "Original invoice",
        "Replacement invoice",
        "Paid invoice",
        "Against invoice",
        "As per invoice",
        "Related invoice",
        "For reference invoice",
        "Prior invoice",
        "Settled invoice",
    ],
)
def test_second_invoice_with_reference_prefix_is_still_flagged(keyword: str) -> None:
    text = (
        "Invoice no. INV-C02-0101\n"
        "Northbridge Office Supplies Ltd\n"
        "PO-2026-001 Currency: GBP\n"
        f"TOTAL £120.00\n\n{keyword} INV-C02-0102\n"
        "Northbridge Office Supplies Ltd\n"
        "Currency: GBP\nTOTAL £120.00\n"
    )
    assert extraction._multiple_invoice_identifiers(text) is True


def test_multi_invoice_detects_common_labels_and_title_forms() -> None:
    labeled = (
        "Invoice ref: BW-2026-0801\nTOTAL £120.00\n\n"
        "Invoice ref: BW-2026-0802\nTOTAL £90.00\n"
    )
    assert extraction._multiple_invoice_identifiers(labeled) is True
    document_no = (
        "Document No: 2026-1401\nTOTAL £120.00\n\n"
        "Document No: 2026-1402\nTOTAL £90.00\n"
    )
    assert extraction._multiple_invoice_identifiers(document_no) is True
    for first, second in [
        ("INVOICE 2026-0511", "INVOICE 2026-0512"),
        ("Invoice: 2026-0521", "Invoice: 2026-0522"),
        ("Invoice Ref 2026-0531", "Invoice Ref 2026-0532"),
        ("INVOICE 2026 0541", "INVOICE 2026 0542"),
        ("Invoice-2026-0571", "Invoice-2026-0572"),
        ("INVOICE  2026-0581", "INVOICE  2026-0582"),
    ]:
        text = f"{first}\nTOTAL £120.00\n\n{second}\nTOTAL £90.00\n"
        assert extraction._multiple_invoice_identifiers(text) is True, first


def test_multi_invoice_uses_contrast_ocr_text() -> None:
    primary = (
        "INVOICE INV-C02-CONTRAST-0101\n"
        "Northbridge Office Supplies Ltd\n"
        "Currency: GBP\nTOTAL £120.00\n"
    )
    contrast = "Invoice no. INV-C02-CONTRAST-0102\nTOTAL 120.00\n"
    assert extraction._multiple_invoice_identifiers(primary) is False
    assert (
        extraction._multiple_invoice_identifiers_in_texts(primary, contrast) is True
    )


# --- B. currency identity detection ----------------------------------------


@pytest.mark.parametrize(
    "total_line",
    [
        "TOTAL AUD $120.00",
        "TOTAL CAD $120.00",
        "TOTAL NZD $120.00",
        "TOTAL HKD $120.00",
        "TOTAL SGD $120.00",
        "TOTAL AUD$120.00",
        "TOTAL CAD$120.00",
        "TOTAL SG$120.00",
        "TOTAL JP¥120.00",
        "TOTAL UK£120.00",
        "TOTAL RMB¥120.00",
        "TOTAL KRW 120.00",
        "TOTAL THB 120.00",
        "TOTAL ZAR 120.00",
        "TOTAL RUB 120.00",
        "TOTAL TRY 120.00",
        "TOTAL AED 120.00",
        "TOTAL SAR 120.00",
        "TOTAL IDR 120.00",
        "TOTAL PHP 120.00",
        "TOTAL VND 120.00",
    ],
)
def test_new_currency_prefixes_and_iso_codes_conflict_with_usd(
    total_line: str,
) -> None:
    text = f"Currency: USD\nTOTAL 120.00\n{total_line}\n"
    assert extraction._currency_symbol_conflict(text, "USD") is True, total_line


@pytest.mark.parametrize(
    "header",
    [
        "Currency: EURO",
        "Currency: Euros",
        "Currency: Renminbi",
        "Currency: British Pounds",
        "Currency: Pound Sterling",
    ],
)
def test_spelled_currency_headers_differ_from_usd(header: str) -> None:
    text = f"{header}\nTOTAL 120.00\n"
    assert extraction._currency_symbol_conflict(text, "USD") is True, header


def test_spelled_us_dollar_header_maps_to_usd() -> None:
    text = "Currency: US Dollar\nTOTAL 120.00\n"
    assert extraction._currency_identities_in_ocr(text) == {"USD"}
    assert extraction._currency_symbol_conflict(text, "USD") is False


@pytest.mark.parametrize(
    "tail",
    [
        "services",
        "remit",
        "approx",
        "equivalent",
        "charges",
        "see above",
        "in words",
        "in total",
        "fees",
        "payments",
    ],
)
def test_usd_symbols_with_trailing_prose_still_conflict_with_gbp(tail: str) -> None:
    text = (
        "INVOICE INV-C02-PROSE\n"
        "Currency: GBP\n"
        f"Consulting services $100.00 {tail}\n"
        f"Subtotal $100.00 {tail}\n"
        f"TOTAL $120.00 {tail}\n"
    )
    assert extraction._currency_symbol_conflict(text, "GBP") is True


@pytest.mark.parametrize(
    "description",
    [
        "Reimbursement reference - 100 USD visa fee",
        "Reimbursement reference - 100 USD each",
        "Reimbursement reference - 100 (USD) visa fee",
        "Reimbursement reference - USD (100) visa fee",
        "Reimbursement reference - USD 100 total",
        "Reimbursement reference - USD 100 each",
        "Reimbursement reference - USD 100.",
        "Reimbursement reference - USD 100/unit",
        "Reimbursement reference - USD 100, visa fee",
        "Reimbursement USD 100 only 2 £210.00 20% £420.00",
        "Reference fee 100 USD 2 £210.00 20% £420.00",
        "Reimbursement 100 (USD) 2 £210.00 20% £420.00",
    ],
)
def test_currency_references_in_descriptions_do_not_false_positive(
    description: str,
) -> None:
    text = (
        "INVOICE INV-C02-DESC\n"
        "Northbridge Office Supplies Ltd\n"
        "Currency: GBP\n"
        f"{description}\n"
        "Consulting services 1 100.00 20% 100.00\n"
        "Subtotal 100.00 Tax 20.00 TOTAL £120.00\n"
    )
    assert extraction._currency_symbol_conflict(text, "GBP") is False


def test_payable_in_currency_declaration_is_detected() -> None:
    text = (
        "INVOICE INV-C02-EUR\n"
        "Currency: EUR\n"
        "Subtotal €2,400.00\nTax €456.00\nTOTAL €2,856.00\n"
        "All amounts are payable in USD\n"
    )
    assert extraction._currency_symbol_conflict(text, "EUR") is True


# --- C. identifier normalization (Hangul fillers/homoglyphs) ---------------


@pytest.mark.parametrize(
    "variant",
    [
        "INV-2026-0001\u3164",
        "INV-2026-0001\u115f",
        "INV-2026-0001\u1160",
        "INV-2026-0001\uffa0",
        "\u0131NV-2026-0001",
        "INV-2026-\u00d8001",
        "INV-2026-00\u00d81",
        "\u04c0NV-2026-0001",
        "\u01c0NV-2026-0001",
        "\u0196NV-2026-0001",
    ],
)
def test_identifier_fillers_and_homoglyphs_block_duplicate(variant: str) -> None:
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


def test_ascii_zero_and_letter_o_remain_distinct() -> None:
    from app.validation import _norm_identifier

    assert _norm_identifier("INV-2026-0001") != _norm_identifier("INV-2026-OOO1")


# --- D. VAT-inclusive per-line rounding ------------------------------------


def _vat_invoice(unit: str, count: int, subtotal: str, tax: str, total: str) -> Invoice:
    return _invoice(
        invoice_number=f"INV-C02-VAT-{unit}-{count}",
        invoice_date=date(2026, 12, 22),
        due_date=date(2027, 1, 22),
        line_items=[
            {
                "description": f"Item {index} (VAT included)",
                "quantity": Decimal("1"),
                "unit_price": Decimal(unit),
                "tax_rate": Decimal("0.20"),
            }
            for index in range(1, count + 1)
        ],
        subtotal=Decimal(subtotal),
        tax_amount=Decimal(tax),
        total=Decimal(total),
    )


@pytest.mark.parametrize(
    ("unit", "count", "subtotal", "tax", "total"),
    [
        ("0.33", 5, "1.35", "0.30", "1.65"),
        ("1.00", 5, "4.15", "0.85", "5.00"),
        ("0.44", 10, "3.70", "0.70", "4.40"),
    ],
)
def test_vat_inclusive_per_line_rounding_is_accepted(
    unit: str, count: int, subtotal: str, tax: str, total: str
) -> None:
    invoice = _vat_invoice(unit, count, subtotal, tax, total)
    result = validate_invoice(
        invoice,
        load_suppliers(),
        load_purchase_orders(),
        load_processed_invoices(),
    )
    assert result.passed is True, _codes(result)
    assert result.exceptions == []


def test_vat_inclusive_per_line_still_checks_total() -> None:
    invoice = _vat_invoice("0.33", 5, "1.35", "0.30", "1.67")
    result = validate_invoice(
        invoice,
        load_suppliers(),
        load_purchase_orders(),
        load_processed_invoices(),
    )
    assert "TOTAL_MISMATCH" in _codes(result)
    assert result.passed is False


# --- E. localized discount labels ------------------------------------------


@pytest.mark.parametrize(
    "label",
    ["Skonto 2%", "Skontoabzug", "Korting 2%", "Kortingskorting", "Skonto"],
)
def test_localized_discount_labels_are_accepted(label: str) -> None:
    assert _is_discount_label(label) is True


@pytest.mark.parametrize(
    "label",
    ["Credit card processing fee", "No discount applied", "Refund policy notice"],
)
def test_localized_discount_extension_keeps_unrelated_rejections(label: str) -> None:
    assert _is_discount_label(label) is False


@pytest.mark.parametrize(
    ("payload", "expected_codes"),
    [
        (
            {
                **BASE_PAYLOAD,
                "invoice_number": "INV-2026-1303",
                "vendor_name": "Brightwell Consulting GmbH",
                "invoice_date": "2026-12-22",
                "due_date": "2027-01-22",
                "currency": "EUR",
                "po_number": "PO-2026-002",
                "line_items": [
                    {
                        "description": "AI workflow discovery workshop",
                        "quantity": "1",
                        "unit_price": "2400.00",
                        "tax_rate": "0.19",
                    },
                    {
                        "description": "Skonto 2%",
                        "quantity": "1",
                        "unit_price": "-48.00",
                        "tax_rate": "0.19",
                    },
                ],
                "subtotal": "2352.00",
                "tax_amount": "446.88",
                "total": "2798.88",
            },
            "Skonto 2%",
        ),
        (
            {
                **BASE_PAYLOAD,
                "invoice_number": "INV-2026-1306",
                "vendor_name": "Greenline Packaging BV",
                "invoice_date": "2026-12-22",
                "due_date": "2027-01-22",
                "currency": "EUR",
                "po_number": "PO-2026-006",
                "line_items": [
                    {
                        "description": "Packaging design",
                        "quantity": "1",
                        "unit_price": "2000.00",
                        "tax_rate": "0.19",
                    },
                    {
                        "description": "Korting 2%",
                        "quantity": "1",
                        "unit_price": "-40.00",
                        "tax_rate": "0.19",
                    },
                ],
                "subtotal": "1960.00",
                "tax_amount": "372.40",
                "total": "2332.40",
            },
            "Korting 2%",
        ),
    ],
)
def test_localized_discount_invoice_parses_and_passes(
    payload: dict, expected_codes: str
) -> None:
    invoice = extraction.parse_extraction(json.dumps(payload))
    assert invoice.line_items[1].description == expected_codes
    result = validate_invoice(
        invoice,
        load_suppliers(),
        load_purchase_orders(),
        load_processed_invoices(),
    )
    assert result.passed is True, _codes(result)


# --- F. huge integer model JSON --------------------------------------------


def test_huge_integer_literal_in_model_json_is_controlled_error() -> None:
    raw = json.dumps(BASE_PAYLOAD).replace(
        '"total": "120.00"', '"total": ' + "9" * 5000
    )
    with pytest.raises(extraction.ExtractionParseError):
        extraction.parse_extraction(raw)


def test_huge_integer_literal_in_vision_json_is_controlled_error() -> None:
    vision = {
        "invoice_number": "INV-C02-VISION-001",
        "vendor_name": "Northbridge Office Supplies Ltd",
        "invoice_date": "2026-12-01",
        "due_date": "2026-12-31",
        "currency": "GBP",
        "currency_conflict": False,
        "po_number": "PO-2026-001",
        "subtotal": "100.00",
        "tax_amount": "20.00",
        "total": "120.00",
    }
    raw = json.dumps(vision).replace('"total": "120.00"', '"total": ' + "9" * 5000)
    with pytest.raises(vision_review.VisionReviewError):
        vision_review._parse_vision_json(raw)


# --- G. invisible Mn/Me combining marks ------------------------------------


@pytest.mark.parametrize(
    "mark",
    ["\ufe0f", "\ufe00", "\u034f", "\u20e3", "\U000E0100", "\u180b"],
)
def test_invisible_marks_rejected_in_visible_fields_filenames_and_vision(
    mark: str,
) -> None:
    response = client.post(
        "/api/validate",
        json={**BASE_PAYLOAD, "vendor_name": f"Northbridge{mark} Office Supplies Ltd"},
    )
    assert response.status_code == 422
    response = client.post(
        "/api/invoices/upload",
        files={
            "file": (
                f"invoice{mark}fdp.exe.pdf",
                b"%PDF-1.4 synthetic",
                "application/pdf",
            )
        },
    )
    assert response.status_code == 422
    payload = {
        **BASE_PAYLOAD,
        "line_items": [
            {**BASE_PAYLOAD["line_items"][0], "description": f"Consulting{mark} services"}
        ],
    }
    with pytest.raises(extraction.ExtractionParseError):
        extraction.parse_extraction(json.dumps(payload))
    vision = {
        "invoice_number": f"INV-C02-0101{mark}",
        "vendor_name": "Northbridge Office Supplies Ltd",
        "invoice_date": "2026-12-01",
        "due_date": "2026-12-31",
        "currency": "GBP",
        "currency_conflict": False,
        "po_number": "PO-2026-001",
        "subtotal": "100.00",
        "tax_amount": "20.00",
        "total": "120.00",
    }
    with pytest.raises(vision_review.VisionReviewError):
        vision_review._parse_vision_json(json.dumps(vision))


# --- H. vision numeric fields bounded --------------------------------------


@pytest.mark.parametrize("field", ["total", "subtotal", "tax_amount"])
def test_vision_numeric_fields_reject_oversized_text(field: str) -> None:
    vision = {
        "invoice_number": "INV-C02-0101",
        "vendor_name": "Northbridge Office Supplies Ltd",
        "invoice_date": "2026-12-01",
        "due_date": "2026-12-31",
        "currency": "GBP",
        "currency_conflict": False,
        "po_number": "PO-2026-001",
        "subtotal": "100.00",
        "tax_amount": "20.00",
        "total": "120.00",
    }
    vision[field] = "9" * 100_000
    with pytest.raises(vision_review.VisionReviewError):
        vision_review._parse_vision_json(json.dumps(vision))
