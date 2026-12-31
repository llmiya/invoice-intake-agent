from __future__ import annotations

import unicodedata
from decimal import Decimal, DecimalException, ROUND_HALF_UP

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

# Common Cyrillic/Greek lookalikes for identifier matching. ASCII lookalikes
# such as 0/O or 1/I are deliberately not folded because they can be legitimate
# distinctions in two different invoice numbers.
_CONFUSABLE_TRANSLATION = str.maketrans(
    {
        "\u0410": "A", "\u0430": "a",  # Cyrillic A
        "\u0412": "B", "\u0432": "b",  # Cyrillic Ve
        "\u0421": "C", "\u0441": "c",  # Cyrillic Es
        "\u0415": "E", "\u0435": "e",  # Cyrillic Ie
        "\u041d": "H", "\u043d": "h",  # Cyrillic En
        "\u0406": "I", "\u0456": "i",  # Cyrillic Byelorussian-Ukrainian I
        "\u0408": "J", "\u0458": "j",  # Cyrillic Je
        "\u041a": "K", "\u043a": "k",  # Cyrillic Ka
        "\u041c": "M", "\u043c": "m",  # Cyrillic Em
        "\u041e": "O", "\u043e": "o",  # Cyrillic O
        "\u0420": "P", "\u0440": "p",  # Cyrillic Er
        "\u0405": "S", "\u0455": "s",  # Cyrillic Dze
        "\u0422": "T", "\u0442": "t",  # Cyrillic Te
        "\u0423": "Y", "\u0443": "y",  # Cyrillic U
        "\u0425": "X", "\u0445": "x",  # Cyrillic Ha
        "\u0391": "A", "\u03b1": "a",  # Greek Alpha
        "\u0392": "B", "\u03b2": "b",  # Greek Beta
        "\u0395": "E", "\u03b5": "e",  # Greek Epsilon
        "\u0397": "H", "\u03b7": "h",  # Greek Eta
        "\u0399": "I", "\u03b9": "i",  # Greek Iota
        "\u039a": "K", "\u03ba": "k",  # Greek Kappa
        "\u039c": "M", "\u03bc": "m",  # Greek Mu
        "\u039d": "N", "\u03bd": "n",  # Greek Nu
        "\u039f": "O", "\u03bf": "o",  # Greek Omicron
        "\u03a1": "P", "\u03c1": "p",  # Greek Rho
        "\u03a4": "T", "\u03c4": "t",  # Greek Tau
        "\u03a5": "Y", "\u03c5": "y",  # Greek Upsilon
        "\u03a7": "X", "\u03c7": "x",  # Greek Chi
        "\u0396": "Z", "\u03b6": "z",  # Greek Zeta
    }
)


def _strip_invisible(text: str) -> str:
    """Remove zero-width/format/control characters that are not visible identity."""
    return "".join(
        char for char in text if unicodedata.category(char) not in {"Cf", "Cc"}
    )


def _strip_diacritics(text: str) -> str:
    """Fold Latin-style diacritics for vendor matching (Lumière == Lumiere)."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(
        char for char in decomposed if unicodedata.category(char) != "Mn"
    )


def _strip_identifier_marks(text: str) -> str:
    """Remove invisible combining marks (Mn/Me/Mc) and format/control chars."""
    return "".join(
        char
        for char in text
        if unicodedata.category(char) not in {"Cf", "Cc", "Mn", "Me", "Mc"}
    )


def _fold_digits(text: str) -> str:
    """Fold every Unicode decimal digit (Arabic-Indic, Persian, etc.) to ASCII."""
    return "".join(
        str(unicodedata.digit(char))
        if unicodedata.category(char) == "Nd"
        else char
        for char in text
    )


def _norm_text(value: str | None) -> str:
    """Normalize a human-readable name for case/whitespace/Unicode-insensitive matching."""
    text = _strip_diacritics(unicodedata.normalize("NFKC", value or ""))
    text = text.translate(_DASH_TRANSLATION)
    return " ".join(_strip_invisible(text).split()).casefold()


def _norm_identifier(value: str | None) -> str:
    """Normalize an invoice/PO identifier, including invisible/confusable variants."""
    text = unicodedata.normalize("NFKC", value or "")
    text = _strip_identifier_marks(text)
    text = _fold_digits(text).translate(_DASH_TRANSLATION).translate(
        _CONFUSABLE_TRANSLATION
    )
    return "".join(text.split()).casefold()


def _differs_beyond_tolerance(expected: Decimal, actual: Decimal) -> bool:
    try:
        return abs(expected - actual) > MAX_AMOUNT_DRIFT
    except (DecimalException, ArithmeticError):
        return True


def _line_sum(
    invoice: Invoice, *, include_tax: bool
) -> Decimal | None:
    try:
        if include_tax:
            return sum(
                (
                    item.quantity * item.unit_price * item.tax_rate
                    for item in invoice.line_items
                ),
                start=Decimal("0"),
            )
        return sum(
            (item.quantity * item.unit_price for item in invoice.line_items),
            start=Decimal("0"),
        )
    except (DecimalException, ArithmeticError):
        return None


def _line_tax_values(invoice: Invoice) -> tuple[Decimal | None, Decimal | None]:
    """Return aggregate tax and the sum of per-line cent-rounded tax."""
    try:
        aggregate = sum(
            (
                item.quantity * item.unit_price * item.tax_rate
                for item in invoice.line_items
            ),
            start=Decimal("0"),
        )
        per_line_rounded = sum(
            (
                (item.quantity * item.unit_price * item.tax_rate).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
                for item in invoice.line_items
            ),
            start=Decimal("0"),
        )
        return aggregate, per_line_rounded
    except (DecimalException, ArithmeticError):
        return None, None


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

    if invoice.currency_symbol_conflict:
        _add(
            exceptions,
            ExceptionCode.CURRENCY_SYMBOL_CONFLICT,
            "blocking",
            "The invoice currency symbol conflicts with the stated currency code; "
            "review the currency before payment.",
            "currency",
        )

    if invoice.multiple_invoices_detected:
        _add(
            exceptions,
            ExceptionCode.MULTIPLE_INVOICES_DETECTED,
            "blocking",
            "Multiple distinct invoice numbers were detected in one document; "
            "split the document and review each invoice separately.",
            "invoice_number",
        )

    expected_subtotal = _line_sum(invoice, include_tax=False)
    if expected_subtotal is None:
        _add(
            exceptions,
            ExceptionCode.AMOUNT_MISMATCH,
            "blocking",
            "Line-item subtotal could not be calculated safely; check the amounts.",
            "subtotal",
        )
    elif invoice.subtotal < 0:
        _add(
            exceptions,
            ExceptionCode.AMOUNT_MISMATCH,
            "blocking",
            f"The stated subtotal is {invoice.subtotal}; monetary amounts must be non-negative.",
            "subtotal",
        )
    elif _differs_beyond_tolerance(expected_subtotal, invoice.subtotal):
        _add(
            exceptions,
            ExceptionCode.AMOUNT_MISMATCH,
            "blocking",
            f"Line items sum to {expected_subtotal}, but the stated subtotal is {invoice.subtotal}.",
            "subtotal",
        )

    expected_tax, expected_tax_per_line = _line_tax_values(invoice)
    if expected_tax is None and expected_tax_per_line is None:
        _add(
            exceptions,
            ExceptionCode.TAX_MISMATCH,
            "blocking",
            "Line-item tax could not be calculated safely; check the amounts.",
            "tax_amount",
        )
    elif invoice.tax_amount < 0:
        _add(
            exceptions,
            ExceptionCode.TAX_MISMATCH,
            "blocking",
            f"The stated tax amount is {invoice.tax_amount}; monetary amounts must be non-negative.",
            "tax_amount",
        )
    elif not (
        (
            expected_tax is not None
            and not _differs_beyond_tolerance(expected_tax, invoice.tax_amount)
        )
        or (
            expected_tax_per_line is not None
            and not _differs_beyond_tolerance(
                expected_tax_per_line, invoice.tax_amount
            )
        )
    ):
        _add(
            exceptions,
            ExceptionCode.TAX_MISMATCH,
            "blocking",
            f"Calculated tax is {expected_tax} (or {expected_tax_per_line} with "
            f"per-line cent rounding), but the stated tax is {invoice.tax_amount}.",
            "tax_amount",
        )

    try:
        expected_total: Decimal | None = invoice.subtotal + invoice.tax_amount
    except (DecimalException, ArithmeticError):
        expected_total = None
    if expected_total is None:
        _add(
            exceptions,
            ExceptionCode.TOTAL_MISMATCH,
            "blocking",
            "Subtotal plus tax could not be calculated safely; check the amounts.",
            "total",
        )
    elif invoice.total < 0:
        _add(
            exceptions,
            ExceptionCode.TOTAL_MISMATCH,
            "blocking",
            f"The stated total is {invoice.total}; monetary amounts must be non-negative.",
            "total",
        )
    elif _differs_beyond_tolerance(expected_total, invoice.total):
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
            try:
                exceeds_po = (
                    invoice.total
                    > purchase_order.authorized_amount + MAX_AMOUNT_DRIFT
                )
            except (DecimalException, ArithmeticError):
                exceeds_po = True
            if exceeds_po:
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
