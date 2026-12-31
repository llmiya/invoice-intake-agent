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
    contains_invisible_mark,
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
        or (not allow_format_characters and contains_invisible_mark(text))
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
    "POUND STERLING": "GBP",
    "POUNDS STERLING": "GBP",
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
_ISO_CURRENCY_CODES = frozenset(
    """
    AED AFN ALL AMD ANG AOA ARS AUD AWG AZN BAM BBD BDT BGN BHD BIF BMD BND BOB
    BOV BRL BSD BTN BWP BYN BZD CAD CDF CHE CHF CHW CLF CLP CNY COP COU CRC CUC
    CUP CVE CZK DJF DKK DOP DZD EGP ERN ETB EUR FJD FKP GBP GEL GHS GIP GMD GNF
    GTQ GYD HKD HNL HTG HUF IDR ILS INR IQD IRR ISK JMD JOD JPY KES KGS KHR KMF
    KPW KRW KWD KYD KZT LAK LBP LKR LRD LSL LYD MAD MDL MGA MKD MMK MNT MOP MRU
    MUR MVR MWK MXN MXV MYR MZN NAD NGN NIO NOK NPR NZD OMR PAB PEN PGK PHP PKR
    PLN PYG QAR RON RSD RUB RWF SAR SBD SCR SDG SEK SGD SHP SLE SLL SOS SRD SSP
    STN SVC SYP SZL THB TJS TMT TND TOP TRY TTD TWD TZS UAH UGX USD USN UYI UYU
    UYW UZS VED VES VND VUV WST XAF XAG XAU XBA XBB XBC XBD XCD XDR XOF XPD XPF
    XPT XSU XTS XUA XXX YER ZAR ZMW ZWL
    """.split()
)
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
    (r"RMB\s*¥", "CNY"),
    (r"CN\s*¥", "CNY"),
    (r"SG\s*\$", "SGD"),
    (r"JP\s*¥", "JPY"),
    (r"UK\s*£", "GBP"),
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
_PREFIXED_SYMBOL_ALT = "(?i:" + "|".join(
    pattern for pattern, _ in _PREFIXED_SYMBOL_PATTERNS
) + ")"


def _alias_pattern(key: str) -> str:
    return r"\s+".join(re.escape(part) for part in key.split())


_ALIAS_WORD_KEYS = sorted(
    (key for key in _CURRENCY_DETECTION_ALIASES if key not in _ISO_CURRENCY_CODES),
    key=len,
    reverse=True,
)
_ALIAS_ALT = "(?i:" + "|".join(_alias_pattern(key) for key in _ALIAS_WORD_KEYS) + ")"
_CODE_ALT = "|".join(sorted(_ISO_CURRENCY_CODES, key=len, reverse=True))
_CURRENCY_WORD_ALT = rf"(?:{_ALIAS_ALT}|{_CODE_ALT})"
_CURRENCY_TOKEN_RE = re.compile(
    rf"(?<![A-Za-z0-9])(?:{_PREFIXED_SYMBOL_ALT}|{_CURRENCY_WORD_ALT})"
    rf"(?![A-Za-z0-9])"
)
_NUMBER_TEXT = r"\d[\d,]*(?:\.\d+)?"
_CURRENCY_PREFIX_AMOUNT_RE = re.compile(
    rf"(?<![A-Za-z])(?P<token>{_PREFIXED_SYMBOL_ALT}|{_CURRENCY_WORD_ALT})"
    rf"(?:\s*[:]\s*|\s*)"
    rf"(?P<symbol>[£€$¥₹])?\s*(?P<number>{_NUMBER_TEXT})"
)
_CURRENCY_SUFFIX_AMOUNT_RE = re.compile(
    rf"(?P<number>{_NUMBER_TEXT})\s*"
    rf"(?P<token>{_PREFIXED_SYMBOL_ALT}|{_CURRENCY_WORD_ALT})(?![A-Za-z0-9])"
)
_CURRENCY_PAREN_SUFFIX_RE = re.compile(
    rf"(?P<number>{_NUMBER_TEXT})\s*[\(\[]\s*(?P<token>{_CURRENCY_WORD_ALT})\s*[\)\]]"
)
_CURRENCY_PAREN_PREFIX_RE = re.compile(
    rf"(?<![A-Za-z])(?P<token>{_CURRENCY_WORD_ALT})\s*[\(\[]\s*"
    rf"(?P<number>{_NUMBER_TEXT})\s*[\)\]]"
)
_CURRENCY_HEADER_LINE_RE = re.compile(
    r"\bCurrency\s*[:\-]?\s*(?P<rest>[^\n]*)", re.IGNORECASE
)
_AMOUNTS_IN_CURRENCY_RE = re.compile(
    rf"(?i:\b(?:all\s+)?(?:amounts?|payments?|charges?|sums?|invoices?)\s+"
    rf"(?:(?:are|is)\s+)?"
    rf"(?:(?:payable|billed|denominated|stated|due|made|expressed)\s+)?"
    rf"(?:in\s+)?)"
    rf"(?P<token>{_CURRENCY_WORD_ALT})\b"
)
_DECLARED_IN_CURRENCY_RE = re.compile(
    rf"(?i:\b(?:payable|billed|denominated|stated|due|invoiced|charged|expressed)\s+in\s+)"
    rf"(?P<token>{_CURRENCY_WORD_ALT})\b"
)
_SUMMARY_LINE_RE = re.compile(
    r"^[\W_]*(?:GRAND\s+TOTAL|INVOICE\s+TOTAL|TOTAL|SUB[\s\-]?TOTAL|TAX|VAT|"
    r"AMOUNT(?:\s+DUE)?|BALANCE(?:\s+DUE)?|DUE|PAYABLE|NET|GROSS)\b",
    re.IGNORECASE,
)
_INVOICE_ID_RE = re.compile(
    r"\bINV(?=[\s\-_/.#]*[A-Za-z]{0,3}\d)"
    r"[\s\-_/.#]*[A-Za-z0-9]+(?:[-_/.#]+[A-Za-z0-9]+)*"
    r"(?:[ \t]+[A-Za-z0-9]*\d[A-Za-z0-9]*)*",
    re.IGNORECASE,
)
_INVOICE_LABEL_RE = re.compile(
    r"\b(?:"
    r"Invoice(?:\s*(?:no\.?|num\.?|number|ref\.?|reference|id)(?=[\s:#]))?"
    r"|Tax\s+Invoice(?:\s*(?:no\.?|num\.?|number|ref\.?|reference|id)(?=[\s:#]))?"
    r"|(?:Document|Doc\.?|Bill)\s*(?:no\.?|num\.?|number|ref\.?|reference|id|#)"
    r"(?=[\s:#])"
    r")"
    r"[ \t]*[:#-]?[ \t]*"
    r"(?P<id>[A-Za-z0-9]+(?:[._/#-]+[A-Za-z0-9]+)*"
    r"(?:[ \t]+[A-Za-z0-9]*\d[A-Za-z0-9]*)*)",
    re.IGNORECASE,
)
_REFERENCE_MENTION_RE = re.compile(
    r"(?:"
    r"replaces?\s+invoice|"
    r"replaced\s+by(?:\s+invoice)?|"
    r"see(?:\s+invoice)?|"
    r"referencing\s+invoice|"
    r"referenced\s+by(?:\s+invoice)?|"
    r"payment\s+of\s+invoice|"
    r"credit\s+note\s+for(?:\s+invoice)?|"
    r"corrects\s+invoice|"
    r"please\s+check\s+invoice|"
    r"please\s+quote(?:\s+the)?(?:\s+invoice(?:\s+number)?)?|"
    r"for\s+details\s+see|"
    r"includes?\s+activity\s+from\s+invoice|"
    r"activity\s+from\s+invoice"
    r")\s*$",
    re.IGNORECASE,
)


_PREFIXED_SYMBOL_MAP = {
    "US$": "USD",
    "CA$": "CAD",
    "AU$": "AUD",
    "NZ$": "NZD",
    "HK$": "HKD",
    "MX$": "MXN",
    "NT$": "TWD",
    "RMB¥": "CNY",
    "CN¥": "CNY",
    "SG$": "SGD",
    "JP¥": "JPY",
    "UK£": "GBP",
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
    if key in _CURRENCY_DETECTION_ALIASES:
        return _CURRENCY_DETECTION_ALIASES[key]
    if key in _ISO_CURRENCY_CODES:
        return key
    return None


_CURRENCY_SYMBOL_CHARS = frozenset("£€$¥₹")


def _currency_match_candidates(line: str) -> list[tuple[str, int, bool]]:
    """Return (identity, start offset, has_symbol) monetary candidates on a line."""
    candidates: list[tuple[str, int, bool]] = []
    for regex in (
        _CURRENCY_PREFIX_AMOUNT_RE,
        _CURRENCY_SUFFIX_AMOUNT_RE,
        _CURRENCY_PAREN_SUFFIX_RE,
        _CURRENCY_PAREN_PREFIX_RE,
    ):
        for match in regex.finditer(line):
            token = match.groupdict().get("token") or ""
            mapped = _map_currency_token(token)
            if not mapped:
                continue
            symbol = match.groupdict().get("symbol") or ""
            has_symbol = bool(symbol) or any(
                char in _CURRENCY_SYMBOL_CHARS for char in token
            )
            candidates.append((mapped, match.start(), has_symbol))
    return candidates


def _line_without_currency_amounts(line: str) -> str:
    stripped = line
    for regex in (
        _CURRENCY_PREFIX_AMOUNT_RE,
        _CURRENCY_SUFFIX_AMOUNT_RE,
        _CURRENCY_PAREN_SUFFIX_RE,
        _CURRENCY_PAREN_PREFIX_RE,
    ):
        stripped = regex.sub(" ", stripped)
    return stripped


def _line_is_bare_currency_amount(line: str) -> bool:
    return not any(char.isalpha() for char in _line_without_currency_amounts(line))


def _currency_identities_in_ocr(ocr_text: str) -> set[str]:
    text = unicodedata.normalize("NFKC", ocr_text)
    identities: set[str] = set()

    for line in text.splitlines():
        if not line.strip():
            continue

        for header in _CURRENCY_HEADER_LINE_RE.finditer(line):
            for match in _CURRENCY_TOKEN_RE.finditer(header.group("rest")):
                mapped = _map_currency_token(match.group(0))
                if mapped:
                    identities.add(mapped)

        for regex in (_AMOUNTS_IN_CURRENCY_RE, _DECLARED_IN_CURRENCY_RE):
            for match in regex.finditer(line):
                mapped = _map_currency_token(match.group("token"))
                if mapped:
                    identities.add(mapped)

        candidates = _currency_match_candidates(line)
        if not candidates:
            continue

        symbol_starts = [start for _mapped, start, has_symbol in candidates if has_symbol]
        if symbol_starts:
            # A line that already has symbol-tagged amount columns: alphabetic
            # code mentions appearing before the first amount column are
            # description references (e.g. "Reimbursement USD 100 only ...
            # 2 £210.00 20% £420.00"). Code tokens after a symbol still count
            # so genuine mixed-currency lines are not hidden.
            first_symbol = min(symbol_starts)
            for mapped, start, has_symbol in candidates:
                if has_symbol or start >= first_symbol:
                    identities.add(mapped)
        elif (
            _SUMMARY_LINE_RE.match(line)
            or "%" in line
            or _line_is_bare_currency_amount(line)
        ):
            # Alphabetic code/spelled currency amounts need amount-row
            # structure. A prose sentence such as "Reimbursement reference -
            # 100 USD visa fee" has words and no amount-row markers, so it is
            # not treated as the invoice currency.
            for mapped, _start, _has_symbol in candidates:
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


def _normalize_invoice_token(token: str) -> str:
    text = unicodedata.normalize("NFKC", token).upper()
    normalized = re.sub(r"[^A-Z0-9]", "", text)
    # "2026-0201" and "INV-2026-0201" are the same invoice number printed in
    # two formats. Keep digits/letters otherwise distinct (0/O, 1/I).
    if (
        normalized.startswith("INV")
        and len(normalized) > 3
        and any(char.isdigit() for char in normalized[3:])
    ):
        normalized = normalized[3:]
    return normalized


def _is_reference_mention(text: str, start: int) -> bool:
    prefix = text[max(0, start - 160) : start]
    return bool(_REFERENCE_MENTION_RE.search(prefix))


def _multiple_invoice_identifiers(ocr_text: str) -> bool:
    """Detect distinct invoice-number identifiers anchored as invoice numbers.

    Prose footers such as "Please quote the invoice number with your payment"
    or "See invoice INV-2026-0087" are references, not second invoices. Plain
    numeric labels/titles and common labels (Invoice ref, Document No, Bill
    No, ...) are supported, and the same number with/without the INV prefix
    is counted once.
    """
    text = unicodedata.normalize("NFKC", ocr_text)
    identifiers: set[str] = set()
    for regex, group in ((_INVOICE_ID_RE, 0), (_INVOICE_LABEL_RE, "id")):
        for match in regex.finditer(text):
            token = match.group(group) if group else match.group(0)
            start = match.start(group) if group else match.start()
            if not any(char.isdigit() for char in token):
                continue
            if _is_reference_mention(text, start):
                continue
            normalized = _normalize_invoice_token(token)
            if normalized:
                identifiers.add(normalized)
    return len(identifiers) > 1


def _multiple_invoice_identifiers_in_texts(*texts: str) -> bool:
    """Run multi-invoice detection across primary and contrast OCR texts."""
    combined = "\n".join(text for text in texts if text)
    return _multiple_invoice_identifiers(combined)


def parse_extraction(raw: str) -> Invoice:
    """Parse and validate the model's JSON output into an Invoice."""
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        data = json.loads(text)
    except (ValueError, RecursionError, UnicodeError) as exc:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if not match:
            raise ExtractionParseError("Model output was not valid JSON.") from exc
        try:
            data = json.loads(match.group(0))
        except (ValueError, RecursionError, UnicodeError) as inner:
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
    contrast_text = ""
    if not _currency_symbol_conflict(ocr_text, invoice.currency.value):
        contrast_text = _contrast_ocr_text(pdf_bytes)
        if contrast_text:
            currency_text = ocr_text + "\n" + contrast_text
    if _currency_symbol_conflict(currency_text, invoice.currency.value):
        updates["currency_symbol_conflict"] = True
    if _multiple_invoice_identifiers_in_texts(ocr_text, contrast_text):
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
