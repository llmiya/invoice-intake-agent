from __future__ import annotations

from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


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


class LineItem(BaseModel):
    description: str = Field(min_length=1)
    quantity: Decimal = Field(gt=0)
    unit_price: Decimal = Field(ge=0)
    tax_rate: Decimal = Field(ge=0, le=1)


class Invoice(BaseModel):
    invoice_number: str = Field(min_length=1)
    vendor_name: str = Field(min_length=1)
    vendor_address: str | None = None
    customer_name: str | None = None
    invoice_date: date
    due_date: date | None = None
    currency: Currency
    po_number: str | None = None
    line_items: list[LineItem] = Field(min_length=1)
    subtotal: Decimal
    tax_amount: Decimal
    total: Decimal

    model_config = ConfigDict(extra="ignore")


class Supplier(BaseModel):
    vendor_id: str
    name: str
    vat_id: str | None = None
    country: str


class PurchaseOrder(BaseModel):
    po_number: str
    supplier_name: str
    currency: Currency
    authorized_amount: Decimal = Field(ge=0)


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
    filename: str
    size_bytes: int
    status: Literal["uploaded"]
    message: str


class ExtractionResponse(Invoice):
    """Extracted invoice fields plus metadata about how they were produced."""

    filename: str
    model: str
    ocr_engine: str = "tesseract"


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
