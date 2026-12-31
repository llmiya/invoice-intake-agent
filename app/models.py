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
_DISCOUNT_DESCRIPTION_RE = re.compile(
    r"\b(discount|rebate|credit|refund|adjustment)\b", re.IGNORECASE
)


def _reject_control_characters(value: str | None) -> str | None:
    """Reject C0/C1 controls and Unicode line/paragraph separators.

    Leading/trailing whitespace is handled by the extraction normalizer; any
    control or line-breaking character that remains inside a field is a
    data-integrity and log-splitting risk.
    """
    if value is not None and any(
        unicodedata.category(char) in {"Cc", "Zl", "Zp"} for char in value
    ):
        raise ValueError("must not contain control characters or line separators")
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
        if self.unit_price < 0 and not _DISCOUNT_DESCRIPTION_RE.search(
            self.description
        ):
            raise ValueError(
                "negative unit_price is only allowed for discount/credit lines"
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

    model_config = ConfigDict(extra="ignore")

    @field_validator(
        "invoice_number",
        "vendor_name",
        "vendor_address",
        "customer_name",
        "po_number",
    )
    @classmethod
    def _fields_are_plain_text(cls, value: str | None) -> str | None:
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
