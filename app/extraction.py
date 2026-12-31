from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
import time
import unicodedata
import urllib.error
import urllib.request
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from pydantic import ValidationError

from .config import settings
from .models import (
    MAX_CUSTOMER_NAME_LENGTH,
    MAX_INVOICE_NUMBER_LENGTH,
    MAX_LINE_DESCRIPTION_LENGTH,
    MAX_LINE_ITEMS,
    MAX_PO_NUMBER_LENGTH,
    MAX_VENDOR_ADDRESS_LENGTH,
    MAX_VENDOR_NAME_LENGTH,
    ExtractionResponse,
    Invoice,
    contains_bidi_control,
)

OCR_DPI = 200
OCR_TIMEOUT_SECONDS = 120
LLM_TIMEOUT_SECONDS = 120
LLM_ATTEMPTS = 2


class ExtractionError(Exception):
    """Base error for extraction failures. The message is safe to show to users."""

    status_code = 502


class InvalidPdfError(ExtractionError):
    status_code = 422


class OcrUnavailableError(ExtractionError):
    status_code = 503


class LlmError(ExtractionError):
    status_code = 502


class ExtractionParseError(ExtractionError):
    status_code = 502

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        if status_code is not None:
            self.status_code = status_code


SYSTEM_PROMPT = """You are an invoice data extraction engine.
You receive OCR text of a single invoice. Extract the fields below and return
one JSON object only, with no explanation and no markdown fences.

JSON schema:
{
  "invoice_number": string,
  "vendor_name": string,
  "vendor_address": string or null,
  "customer_name": string or null,
  "invoice_date": "YYYY-MM-DD",
  "due_date": "YYYY-MM-DD" or null,
  "currency": "GBP" | "EUR" | "USD",
  "po_number": string or null,
  "line_items": [
    {
      "description": string,
      "quantity": string,
      "unit_price": string,
      "tax_rate": string
    }
  ],
  "subtotal": string,
  "tax_amount": string,
  "total": string
}

Rules:
- Use only values present in the OCR text. Never invent data.
- Dates must be ISO format YYYY-MM-DD.
- currency must be the 3-letter ISO code (GBP, EUR or USD).
- Numeric fields must be plain decimal strings without currency symbols or
  thousands separators, e.g. "1050.00".
- tax_rate is a decimal fraction of the line amount: 20% -> "0.20", 0% -> "0.00".
- quantity is a plain number string as printed, e.g. "2".
- Keep line_items in the order printed on the invoice.
- Use null for due_date or po_number when the invoice does not show one."""


def _detect_rotation_angle(png_bytes: bytes) -> int:
    """Use Tesseract OSD to find a 90/180/270-degree page rotation."""
    tesseract = shutil.which("tesseract")
    if not tesseract:
        return 0
    with tempfile.NamedTemporaryFile(suffix=".png") as handle:
        handle.write(png_bytes)
        handle.flush()
        try:
            completed = subprocess.run(
                [tesseract, handle.name, "stdout", "--psm", "0"],
                capture_output=True,
                text=True,
                timeout=min(OCR_TIMEOUT_SECONDS, 30),
            )
        except (subprocess.TimeoutExpired, OSError):
            return 0
    if completed.returncode != 0:
        return 0
    match = re.search(r"Rotate:\s*(\d+)", completed.stdout)
    if not match:
        return 0
    angle = int(match.group(1)) % 360
    return angle if angle in {90, 180, 270} else 0


def _render_page_png(
    page: Any, dpi: int, threshold: int | None
) -> bytes:
    import pymupdf

    if threshold is None:
        return page.get_pixmap(dpi=dpi).tobytes("png")
    pixmap = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY)
    table = bytes([255 if value > threshold else 0 for value in range(256)])
    samples = pixmap.samples.translate(table)
    thresholded = pymupdf.Pixmap(
        pymupdf.csGRAY, pixmap.width, pixmap.height, samples, False
    )
    return thresholded.tobytes("png")


def render_pdf_pages(
    pdf_bytes: bytes,
    dpi: int = OCR_DPI,
    *,
    auto_orient: bool = False,
    threshold: int | None = None,
) -> list[bytes]:
    """Render each PDF page to a PNG image using PyMuPDF.

    ``auto_orient`` uses local Tesseract OSD to rotate 90/180/270-degree pages
    before rendering; ``threshold`` optionally binarizes a grayscale render for
    the secondary currency-marker OCR pass.
    """
    try:
        import pymupdf
    except ImportError as exc:  # pragma: no cover - dependency is in requirements.txt
        raise OcrUnavailableError("PyMuPDF is not installed; cannot render the PDF.") from exc

    if not pdf_bytes:
        raise InvalidPdfError("The PDF file is empty.")
    if b"%PDF-" not in pdf_bytes[:1024]:
        raise InvalidPdfError("The uploaded file is not a valid PDF.")
    try:
        document = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    except Exception as exc:
        raise InvalidPdfError("Could not read the PDF file.") from exc
    try:
        if getattr(document, "needs_pass", False):
            raise InvalidPdfError("The PDF is encrypted; a password is required.")
        if document.page_count == 0:
            raise InvalidPdfError("The PDF has no pages.")
        if document.page_count > settings.max_pdf_pages:
            raise InvalidPdfError(
                f"The PDF has too many pages ({document.page_count}); "
                f"the maximum is {settings.max_pdf_pages}."
            )
        total_pixels = 0
        for page in document:
            rect = page.rect
            total_pixels += max(1, round(rect.width * dpi / 72)) * max(
                1, round(rect.height * dpi / 72)
            )
            if total_pixels > settings.max_pdf_render_pixels:
                raise InvalidPdfError(
                    "The PDF requires too many rendered pixels; "
                    f"the limit is {settings.max_pdf_render_pixels}."
                )
        images: list[bytes] = []
        for page in document:
            png = _render_page_png(page, dpi, threshold)
            if auto_orient:
                angle = _detect_rotation_angle(png)
                if angle:
                    page.set_rotation((page.rotation + angle) % 360)
                    png = _render_page_png(page, dpi, threshold)
            images.append(png)
        return images
    except InvalidPdfError:
        raise
    except Exception as exc:
        raise InvalidPdfError("Could not read the PDF file.") from exc
    finally:
        try:
            document.close()
        except Exception:
            pass


def _run_tesseract(tesseract: str, image: bytes) -> str:
    with tempfile.NamedTemporaryFile(suffix=".png") as handle:
        handle.write(image)
        handle.flush()
        try:
            completed = subprocess.run(
                [tesseract, handle.name, "stdout", "--psm", "6"],
                capture_output=True,
                text=True,
                timeout=OCR_TIMEOUT_SECONDS,
            )
        except subprocess.TimeoutExpired as exc:
            raise ExtractionError("OCR timed out while reading the PDF.") from exc
        except OSError as exc:
            raise ExtractionError("OCR failed while reading the PDF.") from exc
    if completed.returncode != 0:
        raise ExtractionError("OCR failed while reading the PDF.")
    return completed.stdout.strip()


def ocr_pdf(pdf_bytes: bytes, dpi: int = OCR_DPI) -> str:
    """Render the PDF and run Tesseract OCR over every page."""
    # Validate/render the PDF before checking for Tesseract so malformed,
    # encrypted or disguised files are rejected consistently with 422 even on
    # hosts where OCR is not installed.
    page_images = render_pdf_pages(pdf_bytes, dpi=dpi, auto_orient=True)
    tesseract = shutil.which("tesseract")
    if not tesseract:
        raise OcrUnavailableError(
            "Tesseract OCR is not installed. Install it (macOS: brew install tesseract, "
            "Ubuntu: apt-get install -y tesseract-ocr) and retry."
        )

    texts: list[str] = []
    for image in page_images:
        text = _run_tesseract(tesseract, image)
        if text:
            texts.append(text)

    text = "\n".join(texts).strip()
    if not text:
        raise ExtractionError("No text could be read from the PDF.")
    return text


def _contrast_ocr_text(
    pdf_bytes: bytes, dpi: int = OCR_DPI, threshold: int = 220
) -> str:
    """Optional high-contrast OCR pass used only for currency-marker detection."""
    tesseract = shutil.which("tesseract")
    if not tesseract:
        return ""
    try:
        images = render_pdf_pages(
            pdf_bytes, dpi=dpi, auto_orient=True, threshold=threshold
        )
        texts = [_run_tesseract(tesseract, image) for image in images]
    except (ExtractionError, OSError):
        return ""
    return "\n".join(text for text in texts if text).strip()


def post_chat_completion(
    payload: dict[str, Any], headers: dict[str, str], url: str
) -> dict[str, Any]:
    last_error: Exception | None = None
    for attempt in range(LLM_ATTEMPTS):
        request = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=LLM_TIMEOUT_SECONDS) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            # Never surface request headers (which carry the API key).
            last_error = exc
            if exc.code not in {429, 500, 502, 503, 504} or attempt == LLM_ATTEMPTS - 1:
                break
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_error = exc
            if attempt == LLM_ATTEMPTS - 1:
                break
        time.sleep(1)

    if isinstance(last_error, urllib.error.HTTPError):
        raise LlmError(f"The model provider returned HTTP {last_error.code}.") from last_error
    raise LlmError("Could not reach the model provider.") from last_error


def call_deepseek(ocr_text: str) -> str:
    """Send OCR text to the configured DeepSeek chat model and return its raw output."""
    api_key = settings.deepseek_api_key
    if not api_key:
        raise LlmError("DEEPSEEK_API_KEY is not configured; add it to the local .env file.")

    url = settings.deepseek_base_url.rstrip("/") + "/chat/completions"
    payload = {
        "model": settings.model_name,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": "OCR text of the invoice:\n---\n" + ocr_text + "\n---"},
        ],
        "temperature": 0,
        "response_format": {"type": "json_object"},
        "stream": False,
    }
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }
    body = post_chat_completion(payload, headers, url)
    try:
        content = body["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise LlmError("The model provider returned an unexpected response.") from exc
    if not isinstance(content, str) or not content.strip():
        raise LlmError("The model returned an empty response.")
    return content


_CURRENCY_ALIASES = {
    "GBP": "GBP",
    "£": "GBP",
    "POUND": "GBP",
    "POUNDS": "GBP",
    "BRITISHPOUND": "GBP",
    "EUR": "EUR",
    "€": "EUR",
    "EURO": "EUR",
    "EUROS": "EUR",
    "USD": "USD",
    "$": "USD",
    "US$": "USD",
    "DOLLAR": "USD",
    "DOLLARS": "USD",
}

_DATE_FORMATS = (
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%d %B %Y",
    "%d %b %Y",
    "%B %d, %Y",
    "%b %d, %Y",
    "%B %d %Y",
    "%b %d %Y",
)

_EMPTY_VALUES = {"", "n/a", "na", "none", "null", "-", "--"}


def _clean_number(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float, Decimal)):
        return str(value)
    text = str(value).strip()
    text = text.replace(",", "").replace(" ", "").replace("\u00a0", "")
    text = re.sub(r"[£$€]", "", text)
    return text or None


def _clean_tax_rate(value: Any) -> Any:
    if value is None:
        return None
    text = str(value).strip().replace(" ", "")
    is_percent = text.endswith("%")
    cleaned = _clean_number(text.rstrip("%"))
    if cleaned is None:
        return None
    try:
        rate = Decimal(str(cleaned))
    except InvalidOperation:
        return str(value)
    if is_percent or rate > 1:
        rate = rate / Decimal("100")
    return str(rate)


def _normalize_date(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, date):
        return value.isoformat()
    text = str(value).strip()
    if text.lower() in _EMPTY_VALUES:
        return None
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    return text


def _normalize_currency(value: Any) -> Any:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    key = text.upper().replace(" ", "")
    return _CURRENCY_ALIASES.get(key, _CURRENCY_ALIASES.get(text, key))


def _clean_model_text(value: Any, field: str, max_length: int) -> str:
    """Trim outer whitespace, then reject control characters or oversized text.

    Control characters are never normalized away inside a field: they are a
    data-integrity / log-injection risk, so parse_extraction fails closed with a
    422-flavoured ExtractionParseError before an Invoice is constructed.
    """
    if isinstance(value, (dict, list, tuple, set)):
        raise ExtractionParseError(
            f"Model output field {field} must be a string, not {type(value).__name__}.",
            status_code=422,
        )
    text = str(value or "").strip()
    categories = {unicodedata.category(char) for char in text}
    allow_format_characters = field in {"invoice_number", "po_number"}
    if (
        categories & {"Cc", "Zl", "Zp"}
        or contains_bidi_control(text)
        or ("Cf" in categories and not allow_format_characters)
    ):
        raise ExtractionParseError(
            f"Model output field {field} contains control characters, "
            "invisible format characters, bidi controls or line separators.",
            status_code=422,
        )
    if len(text) > max_length:
        raise ExtractionParseError(
            f"Model output field {field} exceeds the maximum length of {max_length} characters.",
            status_code=422,
        )
    return text


def _clean_optional_text(
    value: Any, field: str, max_length: int
) -> str | None:
    text = _clean_model_text(value, field, max_length)
    if text.lower() in _EMPTY_VALUES:
        return None
    return text


def _normalize_item(item: Any) -> Any:
    if not isinstance(item, dict):
        return item
    normalized = dict(item)
    normalized["description"] = _clean_model_text(
        normalized.get("description") or "",
        "line_items.description",
        MAX_LINE_DESCRIPTION_LENGTH,
    )
    normalized["quantity"] = _clean_number(normalized.get("quantity"))
    normalized["unit_price"] = _clean_number(normalized.get("unit_price"))
    normalized["tax_rate"] = _clean_tax_rate(normalized.get("tax_rate"))
    return normalized


def _normalize_payload(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ExtractionParseError("Model output was not a JSON object.")
    payload = dict(data)
    if "line_items" not in payload and isinstance(payload.get("items"), list):
        payload["line_items"] = payload.pop("items")
    payload["invoice_number"] = _clean_model_text(
        payload.get("invoice_number") or "", "invoice_number", MAX_INVOICE_NUMBER_LENGTH
    )
    payload["vendor_name"] = _clean_model_text(
        payload.get("vendor_name") or "", "vendor_name", MAX_VENDOR_NAME_LENGTH
    )
    payload["vendor_address"] = _clean_optional_text(
        payload.get("vendor_address"), "vendor_address", MAX_VENDOR_ADDRESS_LENGTH
    )
    payload["customer_name"] = _clean_optional_text(
        payload.get("customer_name"), "customer_name", MAX_CUSTOMER_NAME_LENGTH
    )
    payload["invoice_date"] = _normalize_date(payload.get("invoice_date"))
    payload["due_date"] = _normalize_date(payload.get("due_date"))
    payload["currency"] = _normalize_currency(payload.get("currency"))
    payload["po_number"] = _clean_optional_text(
        payload.get("po_number"), "po_number", MAX_PO_NUMBER_LENGTH
    )
    payload["subtotal"] = _clean_number(payload.get("subtotal"))
    payload["tax_amount"] = _clean_number(payload.get("tax_amount"))
    payload["total"] = _clean_number(payload.get("total"))
    items = payload.get("line_items")
    if isinstance(items, list):
        if len(items) > MAX_LINE_ITEMS:
            raise ExtractionParseError(
                f"Model output field line_items exceeds the maximum count of {MAX_LINE_ITEMS}.",
                status_code=422,
            )
        payload["line_items"] = [_normalize_item(item) for item in items]
    return payload


_CURRENCY_DETECTION_ALIASES = {
    "GBP": "GBP",
    "POUND": "GBP",
    "POUNDS": "GBP",
    "STERLING": "GBP",
    "BRITISH POUND": "GBP",
    "BRITISH POUNDS": "GBP",
    "EUR": "EUR",
    "EURO": "EUR",
    "EUROS": "EUR",
    "USD": "USD",
    "DOLLAR": "USD",
    "DOLLARS": "USD",
    "US DOLLAR": "USD",
    "US DOLLARS": "USD",
    "CHF": "CHF",
    "SWISS FRANC": "CHF",
    "SWISS FRANCS": "CHF",
    "CAD": "CAD",
    "AUD": "AUD",
    "NZD": "NZD",
    "JPY": "JPY",
    "CNY": "CNY",
    "INR": "INR",
    "SEK": "SEK",
    "NOK": "NOK",
    "DKK": "DKK",
    "PLN": "PLN",
    "CZK": "CZK",
    "HUF": "HUF",
    "SGD": "SGD",
    "HKD": "HKD",
    "RMB": "CNY",
    "RENMINBI": "CNY",
    "YUAN": "CNY",
    "BRL": "BRL",
    "MXN": "MXN",
    "TWD": "TWD",
}
_CURRENCY_SYMBOLS = {"£": "GBP", "€": "EUR", "$": "USD", "¥": "JPY", "₹": "INR"}
# Longest alternatives first so US$ is not consumed as bare $ (and likewise
# for the other prefixed dollar notations). Whitespace between the prefix and
# the dollar sign is accepted ("US $120.00").
_PREFIXED_SYMBOL_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"US\s*\$", "USD"),
    (r"CA\s*\$", "CAD"),
    (r"AU\s*\$", "AUD"),
    (r"NZ\s*\$", "NZD"),
    (r"HK\s*\$", "HKD"),
    (r"MX\s*\$", "MXN"),
    (r"NT\s*\$", "TWD"),
    (r"CN\s*¥", "CNY"),
    (r"S\s*\$", "SGD"),
    (r"C\s*\$", "CAD"),
    (r"A\s*\$", "AUD"),
    (r"R\s*\$", "BRL"),
    (r"£", "GBP"),
    (r"€", "EUR"),
    (r"\$", "USD"),
    (r"¥", "JPY"),
    (r"₹", "INR"),
)
_PREFIXED_SYMBOL_ALT = "|".join(pattern for pattern, _ in _PREFIXED_SYMBOL_PATTERNS)
_CURRENCY_PHRASE = (
    r"(?:US\s+DOLLARS?|BRITISH\s+POUNDS?|SWISS\s+FRANCS?|[A-Za-z]{3,})"
)
_NUMBER_TEXT = r"\d[\d,]*(?:\.\d+)?"
_CURRENCY_PREFIX_AMOUNT_RE = re.compile(
    rf"(?<![A-Za-z])(?P<token>{_PREFIXED_SYMBOL_ALT}|{_CURRENCY_PHRASE})"
    rf"\s*(?P<number>{_NUMBER_TEXT})",
    re.IGNORECASE,
)
_CURRENCY_SUFFIX_AMOUNT_RE = re.compile(
    rf"(?P<number>{_NUMBER_TEXT})\s*"
    rf"(?P<token>{_PREFIXED_SYMBOL_ALT}|{_CURRENCY_PHRASE})(?![A-Za-z0-9])",
    re.IGNORECASE,
)
_CURRENCY_PAREN_SUFFIX_RE = re.compile(
    rf"(?P<number>{_NUMBER_TEXT})\s*[\(\[]\s*(?P<token>[A-Za-z]{{3,}})\s*[\)\]]"
)
_CURRENCY_PAREN_PREFIX_RE = re.compile(
    rf"(?<![A-Za-z])(?P<token>[A-Za-z]{{3,}})\s*[\(\[]\s*"
    rf"(?P<number>{_NUMBER_TEXT})\s*[\)\]]"
)
_KNOWN_HEADER_CODES = "|".join(
    sorted(
        {
            key
            for key in _CURRENCY_DETECTION_ALIASES
            if len(key) == 3 and key.isalpha()
        },
        key=len,
        reverse=True,
    )
)
_CURRENCY_HEADER_RE = re.compile(
    rf"\bCurrency\s*[:\-]?\s*(?P<code>{_KNOWN_HEADER_CODES})\b",
    re.IGNORECASE,
)
_INVOICE_ID_RE = re.compile(
    r"\bINV(?=[\s\-_/.#]*[A-Za-z]{0,3}\d)"
    r"[\s\-_/.#]*[A-Za-z0-9]+(?:[-_/.#]+[A-Za-z0-9]+)*"
    r"(?:[ \t]+[A-Za-z0-9]*\d[A-Za-z0-9]*)*",
    re.IGNORECASE,
)
_INVOICE_LABEL_RE = re.compile(
    r"\bInvoice\s*(?:(?:no\.?|num\.?)(?=[\s:#])|number(?=[\s:#])|#)\s*[:#]?\s*"
    r"(?P<id>[A-Za-z0-9]+(?:[._/#-]+[A-Za-z0-9]+)*"
    r"(?:[ \t]+[A-Za-z0-9]*\d[A-Za-z0-9]*)*)",
    re.IGNORECASE,
)
_REFERENCE_MENTION_RE = re.compile(
    r"\b(?:replaces?|replacement(?:\s+for)?|references?|refer(?:ring)?\s+to|"
    r"previous(?:ly)?|original|prior|against|paid|settled|as\s+per|"
    r"related(?:\s+to)?|for\s+reference)\b[^\n]{0,40}$",
    re.IGNORECASE,
)
_AMOUNT_TRAILING_CONTEXT_WORDS = frozenset(
    {
        "TOTAL",
        "SUBTOTAL",
        "TAX",
        "VAT",
        "AMOUNT",
        "NET",
        "GROSS",
        "EACH",
        "PER",
        "PLUS",
        "INCL",
        "INCLUDING",
        "EXCL",
        "EXCLUDING",
        "ONLY",
        "AND",
        "OR",
        "AT",
        "OF",
        "TO",
        "FOR",
        "DUE",
        "BALANCE",
        "PAYABLE",
    }
)


_PREFIXED_SYMBOL_MAP = {
    "US$": "USD",
    "CA$": "CAD",
    "AU$": "AUD",
    "NZ$": "NZD",
    "HK$": "HKD",
    "MX$": "MXN",
    "NT$": "TWD",
    "CN¥": "CNY",
    "S$": "SGD",
    "C$": "CAD",
    "A$": "AUD",
    "R$": "BRL",
    "£": "GBP",
    "€": "EUR",
    "$": "USD",
    "¥": "JPY",
    "₹": "INR",
}


def _map_currency_token(token: str) -> str | None:
    token = token.strip()
    if token in _CURRENCY_SYMBOLS:
        return _CURRENCY_SYMBOLS[token]
    compact = re.sub(r"\s+", "", token).upper()
    if compact in _PREFIXED_SYMBOL_MAP:
        return _PREFIXED_SYMBOL_MAP[compact]
    key = " ".join(token.upper().split())
    return _CURRENCY_DETECTION_ALIASES.get(key)


def _prefix_amount_continues_with_words(text: str, end: int) -> bool:
    """Reject a code+number occurrence that is part of prose, not an amount.

    Example: "Reimbursement reference - USD 100 visa fee" mentions USD next
    to a number inside a description, while currency columns are followed by
    line ends, tax rates, more amounts or summary labels.
    """
    tail = text[end : end + 32]
    match = re.match(r"[ \t]+([A-Za-z]+)", tail)
    if not match:
        return False
    return match.group(1).upper() not in _AMOUNT_TRAILING_CONTEXT_WORDS


def _currency_identities_in_ocr(ocr_text: str) -> set[str]:
    text = unicodedata.normalize("NFKC", ocr_text)
    identities: set[str] = set()

    for match in _CURRENCY_HEADER_RE.finditer(text):
        mapped = _map_currency_token(match.group("code"))
        if mapped:
            identities.add(mapped)

    for match in _CURRENCY_PREFIX_AMOUNT_RE.finditer(text):
        if _prefix_amount_continues_with_words(text, match.end()):
            continue
        mapped = _map_currency_token(match.group("token"))
        if mapped:
            identities.add(mapped)

    for match in _CURRENCY_SUFFIX_AMOUNT_RE.finditer(text):
        mapped = _map_currency_token(match.group("token"))
        if mapped:
            identities.add(mapped)

    for match in _CURRENCY_PAREN_SUFFIX_RE.finditer(text):
        mapped = _map_currency_token(match.group("token"))
        if mapped:
            identities.add(mapped)

    for match in _CURRENCY_PAREN_PREFIX_RE.finditer(text):
        mapped = _map_currency_token(match.group("token"))
        if mapped:
            identities.add(mapped)

    return identities


def _currency_symbol_conflict(ocr_text: str, currency: str) -> bool:
    """Flag any printed currency identity that differs from the extracted code.

    Identities are recognized only in explicit ``Currency: XXX`` headers or
    adjacent to a numeric amount, so a ``$`` inside free-text descriptions does
    not trigger a false positive. Mixed identities (for example ``$`` line
    amounts and ``£`` totals) are a conflict even when the extracted currency is
    one of the printed identities.
    """
    identities = _currency_identities_in_ocr(ocr_text)
    return bool(identities) and identities != {currency}


def _multiple_invoice_identifiers(ocr_text: str) -> bool:
    """Detect more than one distinct invoice-number identifier in one upload."""
    text = unicodedata.normalize("NFKC", ocr_text)
    identifiers: set[str] = set()
    for regex, group in ((_INVOICE_ID_RE, 0), (_INVOICE_LABEL_RE, "id")):
        for match in regex.finditer(text):
            line_start = text.rfind("\n", 0, match.start()) + 1
            prefix = text[max(line_start, match.start() - 80) : match.start()]
            if _REFERENCE_MENTION_RE.search(prefix):
                continue
            token = match.group(group) if group else match.group(0)
            normalized = re.sub(r"[^A-Z0-9]", "", token.upper())
            if normalized:
                identifiers.add(normalized)
    return len(identifiers) > 1


def parse_extraction(raw: str) -> Invoice:
    """Parse and validate the model's JSON output into an Invoice."""
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if not match:
            raise ExtractionParseError("Model output was not valid JSON.") from exc
        try:
            data = json.loads(match.group(0))
        except json.JSONDecodeError as inner:
            raise ExtractionParseError("Model output was not valid JSON.") from inner
    if isinstance(data, dict) and isinstance(data.get("invoice"), dict):
        data = data["invoice"]

    payload = _normalize_payload(data)
    try:
        return Invoice.model_validate(payload)
    except ValidationError as exc:
        fields = sorted({str(err["loc"][0]) for err in exc.errors() if err.get("loc")})
        raise ExtractionParseError(
            "Model output did not match the invoice schema (fields: "
            + (", ".join(fields) or "unknown")
            + ")."
        ) from exc


def extract_invoice_with_text(
    pdf_bytes: bytes, filename: str = "invoice.pdf"
) -> tuple[ExtractionResponse, str]:
    """OCR a PDF and return the extracted fields plus the raw OCR text."""
    ocr_text = ocr_pdf(pdf_bytes)
    raw = call_deepseek(ocr_text)
    invoice = parse_extraction(raw)
    updates: dict[str, bool] = {}
    currency_text = ocr_text
    if not _currency_symbol_conflict(ocr_text, invoice.currency.value):
        contrast_text = _contrast_ocr_text(pdf_bytes)
        if contrast_text:
            currency_text = ocr_text + "\n" + contrast_text
    if _currency_symbol_conflict(currency_text, invoice.currency.value):
        updates["currency_symbol_conflict"] = True
    if _multiple_invoice_identifiers(ocr_text):
        updates["multiple_invoices_detected"] = True
    if updates:
        invoice = invoice.model_copy(update=updates)
    response = ExtractionResponse(
        **invoice.model_dump(),
        filename=filename,
        model=settings.model_name,
        ocr_engine="tesseract",
    )
    return response, ocr_text


def extract_invoice_from_pdf(
    pdf_bytes: bytes, filename: str = "invoice.pdf"
) -> ExtractionResponse:
    """OCR a PDF, extract invoice fields with DeepSeek, and return validated fields."""
    response, _ = extract_invoice_with_text(pdf_bytes, filename)
    return response
