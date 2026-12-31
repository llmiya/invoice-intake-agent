from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.models import Invoice, ProcessedInvoice, PurchaseOrder, Supplier
from app.validation import validate_invoice


def make_invoice(**overrides) -> Invoice:
    data = dict(
        invoice_number="INV-TEST-001",
        vendor_name="Northbridge Office Supplies Ltd",
        invoice_date=date(2026, 12, 1),
        due_date=date(2026, 12, 31),
        currency="GBP",
        po_number="PO-2026-001",
        line_items=[
            {
                "description": "Ergonomic office chair",
                "quantity": Decimal("2"),
                "unit_price": Decimal("100"),
                "tax_rate": Decimal("0.20"),
            }
        ],
        subtotal=Decimal("200.00"),
        tax_amount=Decimal("40.00"),
        total=Decimal("240.00"),
    )
    data.update(overrides)
    return Invoice.model_validate(data)


SUPPLIERS = [Supplier(vendor_id="V-001", name="Northbridge Office Supplies Ltd", country="GB")]
PURCHASE_ORDERS = [
    PurchaseOrder(
        po_number="PO-2026-001",
        supplier_name="Northbridge Office Supplies Ltd",
        currency="GBP",
        authorized_amount=Decimal("500.00"),
    )
]
PROCESSED = [
    ProcessedInvoice(
        invoice_number="INV-OLD-001",
        vendor_name="Northbridge Office Supplies Ltd",
        invoice_date=date(2026, 11, 1),
        total=Decimal("100.00"),
        status="approved",
    )
]


def test_valid_invoice_passes() -> None:
    result = validate_invoice(make_invoice(), SUPPLIERS, PURCHASE_ORDERS, PROCESSED)
    assert result.passed is True
    assert result.needs_review is False
    assert result.exceptions == []


def test_subtotal_mismatch_blocks() -> None:
    result = validate_invoice(
        make_invoice(subtotal=Decimal("210.00")),
        SUPPLIERS,
        PURCHASE_ORDERS,
        PROCESSED,
    )
    assert result.passed is False
    assert any(item.code.value == "AMOUNT_MISMATCH" for item in result.exceptions)


def test_tax_mismatch_blocks() -> None:
    result = validate_invoice(
        make_invoice(tax_amount=Decimal("30.00")),
        SUPPLIERS,
        PURCHASE_ORDERS,
        PROCESSED,
    )
    assert result.passed is False
    assert any(item.code.value == "TAX_MISMATCH" for item in result.exceptions)


def test_total_mismatch_blocks() -> None:
    result = validate_invoice(
        make_invoice(total=Decimal("250.00")),
        SUPPLIERS,
        PURCHASE_ORDERS,
        PROCESSED,
    )
    assert result.passed is False
    assert any(item.code.value == "TOTAL_MISMATCH" for item in result.exceptions)


def test_duplicate_invoice_blocks() -> None:
    duplicate = make_invoice(invoice_number="INV-OLD-001")
    result = validate_invoice(duplicate, SUPPLIERS, PURCHASE_ORDERS, PROCESSED)
    assert result.passed is False
    assert any(item.code.value == "DUPLICATE_INVOICE" for item in result.exceptions)


def test_missing_po_warns() -> None:
    result = validate_invoice(make_invoice(po_number=None), SUPPLIERS, PURCHASE_ORDERS, PROCESSED)
    assert result.passed is True
    assert result.needs_review is True
    assert any(item.code.value == "MISSING_PO" for item in result.exceptions)


def test_po_not_found_blocks() -> None:
    result = validate_invoice(
        make_invoice(po_number="PO-DOES-NOT-EXIST"),
        SUPPLIERS,
        PURCHASE_ORDERS,
        PROCESSED,
    )
    assert result.passed is False
    assert any(item.code.value == "PO_NOT_FOUND" for item in result.exceptions)


def test_po_supplier_mismatch_blocks() -> None:
    po = [PURCHASE_ORDERS[0].model_copy(update={"supplier_name": "Another Vendor Ltd"})]
    result = validate_invoice(make_invoice(), SUPPLIERS, po, PROCESSED)
    assert result.passed is False
    assert any(item.code.value == "PO_SUPPLIER_MISMATCH" for item in result.exceptions)


def test_exceeds_po_blocks() -> None:
    po = [PURCHASE_ORDERS[0].model_copy(update={"authorized_amount": Decimal("100.00")})]
    result = validate_invoice(make_invoice(), SUPPLIERS, po, PROCESSED)
    assert result.passed is False
    assert any(item.code.value == "EXCEEDS_PO" for item in result.exceptions)


def test_unknown_vendor_warns() -> None:
    result = validate_invoice(
        make_invoice(vendor_name="Unknown Vendor Ltd"),
        SUPPLIERS,
        PURCHASE_ORDERS,
        PROCESSED,
    )
    # The PO supplier also mismatches; the test is specifically about the vendor-master warning.
    assert any(item.code.value == "VENDOR_NOT_IN_MASTER" for item in result.exceptions)


@pytest.mark.parametrize(
    "invoice_number",
    [
        "INV-OLD-001\u200b",
        "INV-OLD-001\u200c",
        "\ufeffINV-OLD-001",
        "\uff29\uff2e\uff36\uff0d\uff2f\uff2c\uff24\uff0d\uff10\uff10\uff11",
        "INV\u2011OLD\u2011001",
        "INV-OLD-\u200b001",
        "  INV-OLD-001  ",
    ],
)
def test_duplicate_invoice_blocks_unicode_and_whitespace_variants(
    invoice_number: str,
) -> None:
    result = validate_invoice(
        make_invoice(invoice_number=invoice_number),
        SUPPLIERS,
        PURCHASE_ORDERS,
        PROCESSED,
    )
    assert result.passed is False
    assert any(item.code.value == "DUPLICATE_INVOICE" for item in result.exceptions)


@pytest.mark.parametrize(
    ("field", "expected_code"),
    [
        ("subtotal", "AMOUNT_MISMATCH"),
        ("tax_amount", "TAX_MISMATCH"),
        ("total", "TOTAL_MISMATCH"),
    ],
)
@pytest.mark.parametrize("value", [Decimal("-0.005"), Decimal("-0.01")])
def test_negative_monetary_amounts_block_even_within_tolerance(
    field: str, expected_code: str, value: Decimal
) -> None:
    zero_priced = dict(
        line_items=[
            {
                "description": "Free item",
                "quantity": Decimal("1"),
                "unit_price": Decimal("0"),
                "tax_rate": Decimal("0"),
            }
        ],
        subtotal=Decimal("0"),
        tax_amount=Decimal("0"),
        total=Decimal("0"),
    )
    zero_priced[field] = value

    result = validate_invoice(
        make_invoice(**zero_priced), SUPPLIERS, PURCHASE_ORDERS, PROCESSED
    )

    assert result.passed is False
    matching = [item for item in result.exceptions if item.code.value == expected_code]
    assert matching
    assert "non-negative" in matching[0].message


def test_positive_rounding_drift_within_tolerance_is_still_allowed() -> None:
    result = validate_invoice(
        make_invoice(subtotal=Decimal("200.01"), total=Decimal("240.01")),
        SUPPLIERS,
        PURCHASE_ORDERS,
        PROCESSED,
    )
    assert result.passed is True
    assert result.exceptions == []


@pytest.mark.parametrize(
    "invoice_number",
    [
        "INV-2026-0001\ufe0f",
        "INV-2026-0001\ufe0e",
        "INV-2026-0001\U000e0100",
        "INV-2026-0001\u034f",
        "INV-2026-\u034f0001",
        "INV-2026-0001\u20e3",
        "INV-\u0662\u0660\u0662\u0666-\u0660\u0660\u0660\u0661",
        "INV-\u06f2\u06f0\u06f2\u06f6-\u06f0\u06f0\u06f0\u06f1",
        "\u0406NV-2026-0001",
    ],
)
def test_duplicate_invoice_blocks_combining_marks_and_confusables(
    invoice_number: str,
) -> None:
    processed = [
        ProcessedInvoice(
            invoice_number="INV-2026-0001",
            vendor_name="Northbridge Office Supplies Ltd",
            invoice_date=date(2026, 11, 1),
            total=Decimal("100.00"),
            status="approved",
        )
    ]
    result = validate_invoice(
        make_invoice(invoice_number=invoice_number),
        SUPPLIERS,
        PURCHASE_ORDERS,
        processed,
    )
    assert result.passed is False
    assert any(item.code.value == "DUPLICATE_INVOICE" for item in result.exceptions)


@pytest.mark.parametrize(
    "overrides",
    [
        {
            "line_items": [
                {
                    "description": "Overflowing line",
                    "quantity": Decimal("1e999999"),
                    "unit_price": Decimal("1e999999"),
                    "tax_rate": Decimal("0"),
                }
            ],
            "subtotal": Decimal("0"),
            "tax_amount": Decimal("0"),
            "total": Decimal("0"),
        },
        {
            "subtotal": Decimal("9e999999"),
            "tax_amount": Decimal("9e999999"),
            "total": Decimal("0"),
        },
    ],
)
def test_extreme_finite_decimals_block_without_crashing(
    overrides: dict,
) -> None:
    result = validate_invoice(
        make_invoice(**overrides), SUPPLIERS, PURCHASE_ORDERS, PROCESSED
    )
    assert result.passed is False
    assert result.blocking_count >= 1


def test_negative_discount_line_is_allowed_when_labelled() -> None:
    invoice = make_invoice(
        line_items=[
            {
                "description": "Ergonomic office chair",
                "quantity": Decimal("2"),
                "unit_price": Decimal("200.00"),
                "tax_rate": Decimal("0.20"),
            },
            {
                "description": "Loyalty discount",
                "quantity": Decimal("1"),
                "unit_price": Decimal("-50.00"),
                "tax_rate": Decimal("0.20"),
            },
        ],
        subtotal=Decimal("350.00"),
        tax_amount=Decimal("70.00"),
        total=Decimal("420.00"),
    )
    result = validate_invoice(invoice, SUPPLIERS, PURCHASE_ORDERS, PROCESSED)
    assert result.passed is True
    assert result.exceptions == []


def test_negative_unit_price_without_discount_label_is_rejected() -> None:
    with pytest.raises(ValidationError):
        make_invoice(
            line_items=[
                {
                    "description": "Consulting",
                    "quantity": Decimal("1"),
                    "unit_price": Decimal("-100"),
                    "tax_rate": Decimal("0.20"),
                }
            ]
        )


def test_currency_symbol_conflict_flags_review() -> None:
    result = validate_invoice(
        make_invoice(currency_symbol_conflict=True),
        SUPPLIERS,
        PURCHASE_ORDERS,
        PROCESSED,
    )
    assert result.passed is False
    assert any(
        item.code.value == "CURRENCY_SYMBOL_CONFLICT" for item in result.exceptions
    )


@pytest.mark.parametrize("separator", ["\u2028", "\u2029"])
def test_unicode_line_separators_are_rejected_in_text(separator: str) -> None:
    with pytest.raises(ValidationError):
        make_invoice(
            line_items=[
                {
                    "description": f"line1{separator}line2",
                    "quantity": Decimal("1"),
                    "unit_price": Decimal("100"),
                    "tax_rate": Decimal("0.20"),
                }
            ]
        )


@pytest.mark.parametrize(
    "description", ["Loyalty discount", "Volume discounts", "Treuerabatt"]
)
def test_explicit_discount_labels_allow_negative_unit_price(
    description: str,
) -> None:
    invoice = make_invoice(
        line_items=[
            {
                "description": "Ergonomic office chair",
                "quantity": Decimal("2"),
                "unit_price": Decimal("200.00"),
                "tax_rate": Decimal("0.20"),
            },
            {
                "description": description,
                "quantity": Decimal("1"),
                "unit_price": Decimal("-50.00"),
                "tax_rate": Decimal("0.20"),
            },
        ],
        subtotal=Decimal("350.00"),
        tax_amount=Decimal("70.00"),
        total=Decimal("420.00"),
    )
    result = validate_invoice(invoice, SUPPLIERS, PURCHASE_ORDERS, PROCESSED)
    assert result.passed is True
    assert result.exceptions == []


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
def test_unrelated_descriptions_cannot_authorize_negative_price(
    description: str,
) -> None:
    with pytest.raises(ValidationError):
        make_invoice(
            line_items=[
                {
                    "description": description,
                    "quantity": Decimal("1"),
                    "unit_price": Decimal("-10.00"),
                    "tax_rate": Decimal("0"),
                }
            ]
        )


def test_per_line_cent_rounded_tax_is_accepted() -> None:
    line_items = [
        {
            "description": name,
            "quantity": Decimal("1"),
            "unit_price": Decimal("0.33"),
            "tax_rate": Decimal("0.20"),
        }
        for name in (
            "Packing tape",
            "Shipping labels",
            "Bubble wrap",
            "Stretch film",
            "Document wallets",
        )
    ]
    invoice = make_invoice(
        line_items=line_items,
        subtotal=Decimal("1.65"),
        tax_amount=Decimal("0.35"),
        total=Decimal("2.00"),
    )
    result = validate_invoice(invoice, SUPPLIERS, PURCHASE_ORDERS, PROCESSED)
    assert result.passed is True
    assert result.exceptions == []


def test_vendor_matching_ignores_diacritics() -> None:
    suppliers = [
        Supplier(vendor_id="V-003", name="Maison Lumiere SAS", country="FR")
    ]
    purchase_orders = [
        PurchaseOrder(
            po_number="PO-2026-003",
            supplier_name="Maison Lumiere SAS",
            currency="EUR",
            authorized_amount=Decimal("3000.00"),
        )
    ]
    invoice = make_invoice(
        vendor_name="Maison Lumi\u00e8re SAS",
        currency="EUR",
        po_number="PO-2026-003",
        line_items=[
            {
                "description": "Brand strategy workshop",
                "quantity": Decimal("2"),
                "unit_price": Decimal("500.00"),
                "tax_rate": Decimal("0.20"),
            }
        ],
        subtotal=Decimal("1000.00"),
        tax_amount=Decimal("200.00"),
        total=Decimal("1200.00"),
    )
    result = validate_invoice(invoice, suppliers, purchase_orders, [])
    assert result.passed is True
    assert result.exceptions == []


def test_multiple_invoice_flag_blocks_validation() -> None:
    result = validate_invoice(
        make_invoice(multiple_invoices_detected=True),
        SUPPLIERS,
        PURCHASE_ORDERS,
        PROCESSED,
    )
    assert result.passed is False
    assert any(
        item.code.value == "MULTIPLE_INVOICES_DETECTED"
        for item in result.exceptions
    )


def test_bidi_control_in_vendor_name_is_rejected() -> None:
    with pytest.raises(ValidationError):
        make_invoice(vendor_name="Northbridge Office Supplies Ltd\u202e")
