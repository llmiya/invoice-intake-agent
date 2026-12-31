from __future__ import annotations

import unicodedata
from decimal import Decimal

from .models import (
    ExceptionCode,
    Invoice,
    ProcessedInvoice,
    PurchaseOrder,
    Supplier,
    ValidationException,
    ValidationResult,
)


MAX_AMOUNT_DRIFT = Decimal("0.01")

# Unicode dash characters that appear in identifiers and should compare as "-".
_DASH_TRANSLATION = str.maketrans(
    {
        "\u2010": "-",  # hyphen
        "\u2011": "-",  # non-breaking hyphen
        "\u2012": "-",  # figure dash
        "\u2013": "-",  # en dash
        "\u2014": "-",  # em dash
        "\u2015": "-",  # horizontal bar
        "\u2212": "-",  # minus sign
    }
)


def _strip_invisible(text: str) -> str:
    """Remove zero-width/format/control characters that are not visible identity."""
    return "".join(
        char for char in text if unicodedata.category(char) not in {"Cf", "Cc"}
    )


def _norm_text(value: str | None) -> str:
    """Normalize a human-readable name for case/whitespace/Unicode-insensitive matching."""
    text = unicodedata.normalize("NFKC", value or "").translate(_DASH_TRANSLATION)
    return " ".join(_strip_invisible(text).split()).casefold()


def _norm_identifier(value: str | None) -> str:
    """Normalize an invoice/PO identifier, including invisible and full-width variants."""
    text = unicodedata.normalize("NFKC", value or "").translate(_DASH_TRANSLATION)
    return "".join(_strip_invisible(text).split()).casefold()


def _add(
    exceptions: list[ValidationException],
    code: ExceptionCode,
    severity: str,
    message: str,
    field: str | None = None,
) -> None:
    exceptions.append(
        ValidationException(code=code, severity=severity, message=message, field=field)
    )


def validate_invoice(
    invoice: Invoice,
    suppliers: list[Supplier],
    purchase_orders: list[PurchaseOrder],
    processed_invoices: list[ProcessedInvoice],
) -> ValidationResult:
    exceptions: list[ValidationException] = []

    vendor_names = {_norm_text(supplier.name) for supplier in suppliers}
    if _norm_text(invoice.vendor_name) not in vendor_names:
        _add(
            exceptions,
            ExceptionCode.VENDOR_NOT_IN_MASTER,
            "warning",
            "Vendor was not found in the supplier master data.",
            "vendor_name",
        )

    expected_subtotal = sum(
        (item.quantity * item.unit_price for item in invoice.line_items),
        start=Decimal("0"),
    )
    if invoice.subtotal < 0:
        _add(
            exceptions,
            ExceptionCode.AMOUNT_MISMATCH,
            "blocking",
            f"The stated subtotal is {invoice.subtotal}; monetary amounts must be non-negative.",
            "subtotal",
        )
    elif abs(expected_subtotal - invoice.subtotal) > MAX_AMOUNT_DRIFT:
        _add(
            exceptions,
            ExceptionCode.AMOUNT_MISMATCH,
            "blocking",
            f"Line items sum to {expected_subtotal}, but the stated subtotal is {invoice.subtotal}.",
            "subtotal",
        )

    expected_tax = sum(
        (item.quantity * item.unit_price * item.tax_rate for item in invoice.line_items),
        start=Decimal("0"),
    )
    if invoice.tax_amount < 0:
        _add(
            exceptions,
            ExceptionCode.TAX_MISMATCH,
            "blocking",
            f"The stated tax amount is {invoice.tax_amount}; monetary amounts must be non-negative.",
            "tax_amount",
        )
    elif abs(expected_tax - invoice.tax_amount) > MAX_AMOUNT_DRIFT:
        _add(
            exceptions,
            ExceptionCode.TAX_MISMATCH,
            "blocking",
            f"Calculated tax is {expected_tax}, but the stated tax is {invoice.tax_amount}.",
            "tax_amount",
        )

    expected_total = invoice.subtotal + invoice.tax_amount
    if invoice.total < 0:
        _add(
            exceptions,
            ExceptionCode.TOTAL_MISMATCH,
            "blocking",
            f"The stated total is {invoice.total}; monetary amounts must be non-negative.",
            "total",
        )
    elif abs(expected_total - invoice.total) > MAX_AMOUNT_DRIFT:
        _add(
            exceptions,
            ExceptionCode.TOTAL_MISMATCH,
            "blocking",
            f"Subtotal plus tax is {expected_total}, but the stated total is {invoice.total}.",
            "total",
        )

    if invoice.due_date and invoice.due_date < invoice.invoice_date:
        _add(
            exceptions,
            ExceptionCode.INVALID_DATE,
            "warning",
            "Due date is earlier than the invoice date.",
            "due_date",
        )

    if invoice.po_number is None:
        _add(
            exceptions,
            ExceptionCode.MISSING_PO,
            "warning",
            "No purchase order was supplied; the invoice may require manual approval.",
            "po_number",
        )
    else:
        purchase_order = next(
            (
                po
                for po in purchase_orders
                if _norm_identifier(po.po_number) == _norm_identifier(invoice.po_number)
            ),
            None,
        )
        if purchase_order is None:
            _add(
                exceptions,
                ExceptionCode.PO_NOT_FOUND,
                "blocking",
                f"Purchase order {invoice.po_number} was not found.",
                "po_number",
            )
        else:
            if _norm_text(purchase_order.supplier_name) != _norm_text(invoice.vendor_name):
                _add(
                    exceptions,
                    ExceptionCode.PO_SUPPLIER_MISMATCH,
                    "blocking",
                    "The invoice vendor does not match the purchase order supplier.",
                    "po_number",
                )
            if purchase_order.currency != invoice.currency:
                _add(
                    exceptions,
                    ExceptionCode.PO_CURRENCY_MISMATCH,
                    "blocking",
                    "The invoice currency does not match the purchase order currency.",
                    "currency",
                )
            if invoice.total > purchase_order.authorized_amount + MAX_AMOUNT_DRIFT:
                _add(
                    exceptions,
                    ExceptionCode.EXCEEDS_PO,
                    "blocking",
                    "The invoice total exceeds the purchase order authorized amount.",
                    "total",
                )

    duplicate = any(
        _norm_identifier(item.invoice_number) == _norm_identifier(invoice.invoice_number)
        and _norm_text(item.vendor_name) == _norm_text(invoice.vendor_name)
        for item in processed_invoices
    )
    if duplicate:
        _add(
            exceptions,
            ExceptionCode.DUPLICATE_INVOICE,
            "blocking",
            "An invoice with this number and vendor already exists in the processed ledger.",
            "invoice_number",
        )

    blocking_count = sum(1 for item in exceptions if item.severity == "blocking")
    warning_count = sum(1 for item in exceptions if item.severity == "warning")
    return ValidationResult(
        invoice_number=invoice.invoice_number,
        vendor_name=invoice.vendor_name,
        passed=blocking_count == 0,
        needs_review=blocking_count > 0 or warning_count > 0,
        blocking_count=blocking_count,
        warning_count=warning_count,
        exceptions=exceptions,
    )
