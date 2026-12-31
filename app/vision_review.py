from __future__ import annotations

import base64
import json
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, DecimalException, InvalidOperation
from typing import Any

from .config import settings
from .extraction import (
    ExtractionError,
    LlmError,
    post_chat_completion,
    render_pdf_pages,
)
from .models import (
    MAX_INVOICE_NUMBER_LENGTH,
    MAX_PO_NUMBER_LENGTH,
    MAX_VENDOR_NAME_LENGTH,
    Invoice,
    ValidationResult,
    VisionReviewMismatch,
    VisionReviewResult,
    contains_bidi_control,
    contains_invisible_mark,
)


VISION_DPI = 150

# Header/amount fields that the second-pass vision check compares. Line items
# remain the responsibility of the primary OCR extraction and deterministic
# validation in this first version.
VISION_FIELDS: tuple[str, ...] = (
    "invoice_number",
    "vendor_name",
    "invoice_date",
    "due_date",
    "currency",
    "po_number",
    "subtotal",
    "tax_amount",
    "total",
)

_VISION_TEXT_LIMITS = {
    "invoice_number": MAX_INVOICE_NUMBER_LENGTH,
    "vendor_name": MAX_VENDOR_NAME_LENGTH,
    "po_number": MAX_PO_NUMBER_LENGTH,
    "currency": 16,
}
_VISION_TEXT_FIELDS = tuple(_VISION_TEXT_LIMITS)
_VISION_NUMERIC_LIMITS = {"subtotal": 64, "tax_amount": 64, "total": 64}
_VISION_NUMERIC_FIELDS = tuple(_VISION_NUMERIC_LIMITS)


class VisionReviewError(ExtractionError):
    status_code = 502


VISION_PROMPT = """You are an invoice verification engine.
Read the attached invoice image(s) directly and independently. Return one JSON
object only, with no explanation and no markdown fences.

JSON schema:
{
  "invoice_number": string or null,
  "vendor_name": string or null,
  "invoice_date": "YYYY-MM-DD" or null,
  "due_date": "YYYY-MM-DD" or null,
  "currency": "GBP" | "EUR" | "USD" or null,
  "currency_conflict": true | false,
  "po_number": string or null,
  "subtotal": string or null,
  "tax_amount": string or null,
  "total": string or null
}

Rules:
- Use only values visible in the images. Never invent data.
- Do not calculate or infer values that are not printed on the invoice.
- Dates must be ISO format YYYY-MM-DD.
- currency must be the 3-letter ISO code (GBP, EUR or USD).
- Set currency_conflict to true when the currency symbol printed next to the
  amounts disagrees with the printed currency code (for example "$" amounts on
  a EUR-coded invoice), otherwise set it to false.
- Numeric fields must be plain decimal strings without currency symbols or
  thousands separators, e.g. "1260.00".
- Use null when a field is not shown.
- Read the images yourself; do not rely on any other text."""


@dataclass(frozen=True)
class VisionTriggerDecision:
    should_review: bool
    reasons: list[str]


def decide_vision_review(
    validation: ValidationResult,
    *,
    ocr_text: str | None = None,
    force: bool = False,
    enabled: bool | None = None,
) -> VisionTriggerDecision:
    """Decide whether the optional second-pass vision review should run.

    This function is deliberately independent of the HTTP layer so it can be
    reused by the future review queue. The review is opt-in: nothing is sent to
    the vision model unless VISION_REVIEW_ENABLED is true (or enabled=True).
    """
    if enabled is None:
        enabled = settings.vision_review_enabled
    if not enabled:
        return VisionTriggerDecision(False, ["vision_review_disabled"])

    reasons: list[str] = []
    if force:
        reasons.append("forced")
    if validation.needs_review:
        reasons.append("validation_needs_review")
    if ocr_text is not None and len(ocr_text.strip()) < settings.vision_min_ocr_chars:
        reasons.append("ocr_text_short")
    return VisionTriggerDecision(bool(reasons), reasons)


def _clean_text(value: Any) -> str | None:
    if value is None:
        return None
    text = " ".join(str(value).split())
    return text or None


def _clean_vision_text(value: Any, field: str) -> str | None:
    """Apply the primary-extraction text policy before echoing vision output."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise VisionReviewError(
            f"Vision model field {field} must be a string or null."
        )
    # Check the raw value for control/invisible characters before whitespace
    # normalization, then bound the value that may be echoed back in mismatches.
    if any(
        unicodedata.category(char) in {"Cc", "Cf", "Zl", "Zp"}
        for char in value
    ) or contains_bidi_control(value) or contains_invisible_mark(value):
        raise VisionReviewError(
            f"Vision model field {field} contains control or invisible characters."
        )
    text = " ".join(value.split())
    limit = _VISION_TEXT_LIMITS[field]
    if len(text) > limit:
        raise VisionReviewError(
            f"Vision model field {field} exceeds the maximum length of {limit} characters."
        )
    return text or None


def _clean_decimal(value: Any) -> Decimal | None:
    def finite(number: Decimal) -> Decimal | None:
        return number if number.is_finite() else None

    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        try:
            return finite(Decimal(str(value)))
        except InvalidOperation:
            return None
    text = str(value).strip().replace(",", "")
    if len(text) > 64:
        return None
    text = re.sub(r"^[£€$]\s*", "", text)
    try:
        return finite(Decimal(text))
    except InvalidOperation:
        digits = re.sub(r"[^0-9.\-]", "", text)
        try:
            return finite(Decimal(digits)) if digits else None
        except InvalidOperation:
            return None


def _clean_date(value: Any) -> date | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        pass
    for fmt in ("%d %B %Y", "%d %b %Y", "%B %d, %Y", "%b %d, %Y", "%d/%m/%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def _parse_vision_json(raw: str) -> dict[str, Any]:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        data = json.loads(text)
    except (ValueError, RecursionError, UnicodeError) as exc:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if not match:
            raise VisionReviewError("Vision model output was not valid JSON.") from exc
        try:
            data = json.loads(match.group(0))
        except (ValueError, RecursionError, UnicodeError) as inner:
            raise VisionReviewError("Vision model output was not valid JSON.") from inner
    if isinstance(data, dict) and isinstance(data.get("invoice"), dict):
        data = data["invoice"]
    if not isinstance(data, dict):
        raise VisionReviewError("Vision model output was not a JSON object.")

    missing: list[str] = []
    for field in VISION_FIELDS:
        if field not in data:
            if field in {"due_date", "po_number"}:
                data[field] = None
            else:
                missing.append(field)
    if missing:
        raise VisionReviewError(
            "Vision model output was missing fields: " + ", ".join(missing)
        )
    for field in _VISION_TEXT_FIELDS:
        data[field] = _clean_vision_text(data.get(field), field)
    for field in _VISION_NUMERIC_FIELDS:
        value = data.get(field)
        if value is None:
            continue
        if isinstance(value, bool) or not isinstance(value, (str, int, float)):
            raise VisionReviewError(
                f"Vision model field {field} must be a number or string or null."
            )
        if isinstance(value, str) and len(value) > _VISION_NUMERIC_LIMITS[field]:
            raise VisionReviewError(
                f"Vision model field {field} exceeds the maximum length of "
                f"{_VISION_NUMERIC_LIMITS[field]} characters."
            )
    return data


def _call_deepseek_vision(images: list[bytes]) -> str:
    if len(images) > settings.max_pdf_pages:
        raise VisionReviewError(
            f"The vision request has {len(images)} pages; "
            f"the maximum is {settings.max_pdf_pages}."
        )
    api_key = settings.deepseek_api_key
    if not api_key:
        raise VisionReviewError("DEEPSEEK_API_KEY is not configured; add it to the local .env file.")

    blocks: list[dict[str, Any]] = [{"type": "text", "text": VISION_PROMPT}]
    for image in images:
        encoded = base64.b64encode(image).decode("ascii")
        blocks.append(
            {
                "type": "image_url",
                "image_url": {"url": f"data:image/png;base64,{encoded}"},
            }
        )
    payload: dict[str, Any] = {
        "model": settings.vision_model,
        "messages": [{"role": "user", "content": blocks}],
        "temperature": 0,
        "stream": False,
    }
    url = settings.deepseek_base_url.rstrip("/") + "/chat/completions"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }
    try:
        body = post_chat_completion(payload, headers, url)
    except LlmError as exc:
        raise VisionReviewError(str(exc)) from exc

    try:
        content = body["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise VisionReviewError("The vision model returned an unexpected response.") from exc
    if isinstance(content, list):
        content = "".join(
            part.get("text", "")
            for part in content
            if isinstance(part, dict) and part.get("type") == "text"
        )
    if not isinstance(content, str) or not content.strip():
        raise VisionReviewError("The vision model returned an empty response.")
    return content


def _compare_fields(invoice: Invoice, data: dict[str, Any]) -> list[VisionReviewMismatch]:
    mismatches: list[VisionReviewMismatch] = []

    def add(field: str, extracted: str | None, from_image: str | None) -> None:
        mismatches.append(
            VisionReviewMismatch(field=field, extracted=extracted, from_image=from_image)
        )

    for field in ("invoice_number", "vendor_name", "po_number"):
        expected = getattr(invoice, field)
        observed = _clean_text(data.get(field))
        if (expected or "").strip().casefold() != (observed or "").strip().casefold():
            add(field, expected, observed)

    for field in ("invoice_date", "due_date"):
        expected_date = getattr(invoice, field)
        observed_date = _clean_date(data.get(field))
        if expected_date != observed_date:
            add(
                field,
                expected_date.isoformat() if expected_date else None,
                observed_date.isoformat() if observed_date else None,
            )

    expected_currency = invoice.currency.value
    observed_currency = _clean_text(data.get("currency"))
    if observed_currency:
        observed_currency = observed_currency.upper()
    if expected_currency != observed_currency:
        add("currency", expected_currency, observed_currency)
    raw_conflict = data.get("currency_conflict")
    if raw_conflict is True or str(raw_conflict).strip().lower() == "true":
        add(
            "currency",
            expected_currency,
            "currency symbol conflicts with the printed currency code",
        )

    for field in ("subtotal", "tax_amount", "total"):
        expected_amount = getattr(invoice, field)
        observed_amount = _clean_decimal(data.get(field))
        try:
            amounts_match = (
                observed_amount is not None and expected_amount == observed_amount
            )
        except (DecimalException, ArithmeticError):
            amounts_match = False
        if not amounts_match:
            add(
                field,
                str(expected_amount),
                str(observed_amount) if observed_amount is not None else None,
            )

    return mismatches


def review_invoice_with_vision(pdf_bytes: bytes, invoice: Invoice) -> VisionReviewResult:
    """Independently read key fields from invoice images and compare with the
    primary extraction. This never mutates the invoice or overrides the
    deterministic validation rules; callers route mismatches to human review."""
    images = render_pdf_pages(pdf_bytes, dpi=VISION_DPI)
    if not images:
        raise VisionReviewError("The PDF has no pages to review.")
    raw = _call_deepseek_vision(images)
    data = _parse_vision_json(raw)
    mismatches = _compare_fields(invoice, data)
    return VisionReviewResult(
        status="match" if not mismatches else "mismatch",
        model=settings.vision_model,
        reviewed_fields=list(VISION_FIELDS),
        mismatches=mismatches,
        image_count=len(images),
    )
