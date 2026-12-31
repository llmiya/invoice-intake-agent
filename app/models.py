from __future__ import annotations

import re
import unicodedata
from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


# Text limits at the schema boundary. These keep extraction, validation, logs and
# downstream storage bounded while leaving generous room for real invoice text.
MAX_INVOICE_NUMBER_LENGTH = 128
MAX_VENDOR_NAME_LENGTH = 256
MAX_VENDOR_ADDRESS_LENGTH = 512
MAX_CUSTOMER_NAME_LENGTH = 256
MAX_PO_NUMBER_LENGTH = 128
MAX_LINE_DESCRIPTION_LENGTH = 512
MAX_LINE_ITEMS = 200
MAX_FILENAME_LENGTH = 255
BIDI_CONTROL_CHARS = frozenset(
    {
        "\u061c",  # ARABIC LETTER MARK
        "\u200e",  # LEFT-TO-RIGHT MARK
        "\u200f",  # RIGHT-TO-LEFT MARK
        *map(chr, range(0x202A, 0x202F)),
        *map(chr, range(0x2066, 0x206A)),
    }
)
INVISIBLE_MARKS = frozenset(
    {
        "\u034f",  # combining grapheme joiner
        "\u180b", "\u180c", "\u180d", "\u180f",  # Mongolian variation selectors
        "\u20e3",  # combining enclosing keycap
        *map(chr, range(0xFE00, 0xFE10)),  # variation selectors 1-16
        *map(chr, range(0xE0100, 0xE01F0)),  # variation selectors supplement
        "\u115f", "\u1160", "\u3164", "\uffa0",  # Hangul fillers (Lo)
    }
)

_DISCOUNT_LABEL_RE = re.compile(
    r"^(?:(?:loyalty|volume|early|prompt|payment|bulk|trade|partner|customer|"
    r"special|order|invoice|seasonal|clearance|member|introductory|year[- ]end|"
    r"promotional|price|damage|damaged\s+goods|billing|settlement|service|"
    r"quality|late|short|over|under)\s+)*"
    r"(?:discounts?|rebates?|credits?|refunds?|adjustments?|allowances?|"
    r"retentions?|write[- ]?offs?|settlements?|treuerabatt|rabatt|remise|"
    r"descuento|sconto|abattement|r[ée]duction|skonto|skontoabzug|korting|"
    r"kortingskorting)$",
    re.IGNORECASE,
)

_CREDIT_NOTE_RE = re.compile(
    r"^credit\s+(?:notes?|memos?)"
    r"(?:\s+(?:no\.?|number|#)\s*[a-z0-9._/-]+)?$",
    re.IGNORECASE,
)
_REFUND_ISSUED_RE = re.compile(r"^refunds?\s+issued$", re.IGNORECASE)
_TRAILING_DISCOUNT_QUALIFIER_RE = re.compile(
    r"\s*(?:"
    r"\(\s*[-+]?[£€$]?\s*\d+(?:\.\d+)?\s*%?\s*\)"
    r"|[-+]?[£€$]?\s*\d+(?:\.\d+)?\s*%?"
    r")\s*$"
)


def contains_bidi_control(value: str | None) -> bool:
    if not value:
        return False
    return any(char in BIDI_CONTROL_CHARS for char in value)


def contains_invisible_mark(value: str | None) -> bool:
    if not value:
        return False
    return any(char in INVISIBLE_MARKS for char in value)


def _is_discount_label(description: str) -> bool:
    """Only concise, explicit discount/credit labels authorize a negative price.

    A keyword anywhere in a longer phrase (for example "Credit card processing
    fee", "No discount applied" or "Refund policy notice") is not a discount
    authorization. Common localized labels are included for real invoices.
    """
    text = " ".join(description.strip().rstrip(".:;,").split())
    if _CREDIT_NOTE_RE.fullmatch(text) or _REFUND_ISSUED_RE.fullmatch(text):
        return True
    # Explicit labelled lines sometimes repeat the rate or a parenthesized
    # amount ("Loyalty discount 10%", "Loyalty discount (10%)") or use a
    # "Less:" prefix. Strip only a single trailing numeric qualifier; leave
    # arbitrary trailing words such as "credit card processing fee" intact so
    # they remain rejected.
    text = re.sub(r"^(?:less|minus)\s*[:\-]?\s*", "", text, flags=re.IGNORECASE)
    text = _TRAILING_DISCOUNT_QUALIFIER_RE.sub("", text).strip()
    return bool(_DISCOUNT_LABEL_RE.fullmatch(text))


def _reject_control_characters(
    value: str | None, *, allow_format_characters: bool = False
) -> str | None:
    """Reject C0/C1 controls, bidi controls and Unicode line/paragraph separators.

    Leading/trailing whitespace is handled by the extraction normalizer; any
    control or line-breaking character that remains inside a field is a
    data-integrity and log-splitting risk.
    """
    if value is None:
        return value
    for char in value:
        category = unicodedata.category(char)
        if category in {"Cc", "Zl", "Zp"} or contains_bidi_control(char):
            raise ValueError(
                "must not contain control characters, bidi controls or line separators"
            )
        if category == "Cf" and not allow_format_characters:
            raise ValueError("must not contain invisible format characters")
    if not allow_format_characters and contains_invisible_mark(value):
        raise ValueError("must not contain invisible combining or filler characters")
    return value


class Currency(str, Enum):
    GBP = "GBP"
    EUR = "EUR"
    USD = "USD"


class ExceptionCode(str, Enum):
    VENDOR_NOT_IN_MASTER = "VENDOR_NOT_IN_MASTER"
    MISSING_PO = "MISSING_PO"
    PO_NOT_FOUND = "PO_NOT_FOUND"
    PO_SUPPLIER_MISMATCH = "PO_SUPPLIER_MISMATCH"
    PO_CURRENCY_MISMATCH = "PO_CURRENCY_MISMATCH"
    EXCEEDS_PO = "EXCEEDS_PO"
    AMOUNT_MISMATCH = "AMOUNT_MISMATCH"
    TAX_MISMATCH = "TAX_MISMATCH"
    TOTAL_MISMATCH = "TOTAL_MISMATCH"
    DUPLICATE_INVOICE = "DUPLICATE_INVOICE"
    INVALID_DATE = "INVALID_DATE"
    CURRENCY_SYMBOL_CONFLICT = "CURRENCY_SYMBOL_CONFLICT"
    MULTIPLE_INVOICES_DETECTED = "MULTIPLE_INVOICES_DETECTED"


class LineItem(BaseModel):
    description: str = Field(min_length=1, max_length=MAX_LINE_DESCRIPTION_LENGTH)
    quantity: Decimal = Field(gt=0, allow_inf_nan=False)
    # Negative unit prices are allowed for explicit discount rows. The stated
    # subtotal/tax/total remain non-negative and must still reconcile.
    unit_price: Decimal = Field(allow_inf_nan=False)
    tax_rate: Decimal = Field(ge=0, le=1, allow_inf_nan=False)

    @field_validator("description")
    @classmethod
    def _description_is_plain_text(cls, value: str) -> str:
        return _reject_control_characters(value)  # type: ignore[return-value]

    @model_validator(mode="after")
    def _negative_price_only_for_discount_lines(self) -> "LineItem":
        if self.unit_price < 0 and not _is_discount_label(self.description):
            raise ValueError(
                "negative unit_price requires an explicit discount/credit label"
            )
        return self


class Invoice(BaseModel):
    invoice_number: str = Field(min_length=1, max_length=MAX_INVOICE_NUMBER_LENGTH)
    vendor_name: str = Field(min_length=1, max_length=MAX_VENDOR_NAME_LENGTH)
    vendor_address: str | None = Field(default=None, max_length=MAX_VENDOR_ADDRESS_LENGTH)
    customer_name: str | None = Field(default=None, max_length=MAX_CUSTOMER_NAME_LENGTH)
    invoice_date: date
    due_date: date | None = None
    currency: Currency
    po_number: str | None = Field(default=None, max_length=MAX_PO_NUMBER_LENGTH)
    line_items: list[LineItem] = Field(min_length=1, max_length=MAX_LINE_ITEMS)
    subtotal: Decimal = Field(allow_inf_nan=False)
    tax_amount: Decimal = Field(allow_inf_nan=False)
    total: Decimal = Field(allow_inf_nan=False)
    # Set when the OCR text's currency symbols disagree with the extracted
    # currency code (for example "$" amounts on a EUR-coded invoice). It is
    # carried to /api/validate so the deterministic validator flags review.
    currency_symbol_conflict: bool = False
    # Set when OCR sees more than one distinct invoice number in one upload.
    multiple_invoices_detected: bool = False

    model_config = ConfigDict(extra="ignore")

    @field_validator("invoice_number", "po_number")
    @classmethod
    def _identifiers_are_plain_text(cls, value: str | None) -> str | None:
        # Non-bidi format characters are retained on identifiers so the
        # identifier normalizer can collapse zero-width/BOM variants for
        # duplicate detection; visible fields reject them outright.
        return _reject_control_characters(value, allow_format_characters=True)

    @field_validator("vendor_name", "vendor_address", "customer_name")
    @classmethod
    def _visible_fields_are_plain_text(cls, value: str | None) -> str | None:
        return _reject_control_characters(value)


class Supplier(BaseModel):
    vendor_id: str
    name: str
    vat_id: str | None = None
    country: str


class PurchaseOrder(BaseModel):
    po_number: str
    supplier_name: str
    currency: Currency
    authorized_amount: Decimal = Field(ge=0, allow_inf_nan=False)


class ProcessedInvoice(BaseModel):
    invoice_number: str
    vendor_name: str
    invoice_date: date
    total: Decimal
    status: Literal["approved", "exported", "paid"]


class ValidationException(BaseModel):
    code: ExceptionCode
    severity: Literal["info", "warning", "blocking"]
    message: str
    field: str | None = None


class ValidationResult(BaseModel):
    invoice_number: str
    vendor_name: str
    passed: bool
    needs_review: bool
    blocking_count: int
    warning_count: int
    exceptions: list[ValidationException]


class UploadResponse(BaseModel):
    file_id: str
    filename: str = Field(max_length=MAX_FILENAME_LENGTH)
    size_bytes: int
    status: Literal["uploaded"]
    message: str

    @field_validator("filename")
    @classmethod
    def _filename_is_plain_text(cls, value: str) -> str:
        return _reject_control_characters(value)  # type: ignore[return-value]


class ExtractionResponse(Invoice):
    """Extracted invoice fields plus metadata about how they were produced."""

    filename: str = Field(max_length=MAX_FILENAME_LENGTH)
    model: str
    ocr_engine: str = "tesseract"

    @field_validator("filename")
    @classmethod
    def _filename_is_plain_text(cls, value: str) -> str:
        return _reject_control_characters(value)  # type: ignore[return-value]


class VisionReviewMismatch(BaseModel):
    field: str
    extracted: str | None = None
    from_image: str | None = None


class VisionReviewResult(BaseModel):
    status: Literal["match", "mismatch"]
    model: str
    reviewed_fields: list[str]
    mismatches: list[VisionReviewMismatch]
    image_count: int


class VisionReviewResponse(BaseModel):
    triggered: bool
    trigger_reasons: list[str]
    invoice: ExtractionResponse
    validation: ValidationResult
    vision_review: VisionReviewResult | None = None
