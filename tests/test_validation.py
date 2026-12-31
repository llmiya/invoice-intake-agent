from datetime import date
from decimal import Decimal

import pytest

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
