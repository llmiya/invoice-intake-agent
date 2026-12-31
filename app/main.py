from __future__ import annotations

import unicodedata
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from starlette.concurrency import run_in_threadpool

from . import __version__
from .config import UPLOAD_DIR
from .extraction import (
    ExtractionError,
    extract_invoice_from_pdf,
    extract_invoice_with_text,
)
from .models import (
    MAX_FILENAME_LENGTH,
    ExtractionResponse,
    Invoice,
    UploadResponse,
    ValidationResult,
    VisionReviewResponse,
    contains_bidi_control,
    contains_invisible_mark,
)
from .reference import load_processed_invoices, load_purchase_orders, load_suppliers
from .validation import validate_invoice
from .vision_review import decide_vision_review, review_invoice_with_vision


app = FastAPI(
    title="Invoice Intake Agent",
    description="Backend service for invoice extraction, validation, review, and export.",
    version=__version__,
)

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
ALLOWED_SUFFIXES = {".pdf", ".png", ".jpg", ".jpeg"}


def _safe_filename(raw: str | None, default: str) -> str:
    filename = Path(raw or default).name
    if not filename or filename in {".", ".."}:
        filename = default
    if len(filename) > MAX_FILENAME_LENGTH:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Filename is longer than the {MAX_FILENAME_LENGTH}-character limit."
            ),
        )
    if (
        any(unicodedata.category(char) in {"Cc", "Cf", "Zl", "Zp"} for char in filename)
        or contains_bidi_control(filename)
        or contains_invisible_mark(filename)
    ):
        raise HTTPException(
            status_code=422,
            detail="Filename contains control characters, bidi controls or line separators.",
        )
    return filename


def _safe_validation_errors(exc: RequestValidationError) -> list[dict[str, Any]]:
    """Return a bounded, JSON-safe error summary without echoing input.

    Pydantic errors include the rejected input value; for a deeply nested
    value, serializing that input recursively can hit Python's recursion limit.
    Only scalar/type/location information is exposed instead.
    """
    errors: list[dict[str, Any]] = []
    for error in exc.errors()[:50]:
        location = error.get("loc", ())
        if not isinstance(location, (list, tuple)):
            location = (location,)
        errors.append(
            {
                "type": str(error.get("type", ""))[:100],
                "loc": [str(part)[:100] for part in list(location)[:30]],
                "msg": str(error.get("msg", ""))[:500],
            }
        )
    return errors


@app.exception_handler(RequestValidationError)
async def request_validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={"detail": _safe_validation_errors(exc)},
    )


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@app.get("/", response_class=HTMLResponse)
def home() -> str:
    return """
    <html>
      <body style="font-family: Arial, sans-serif; max-width: 760px; margin: 48px auto; line-height: 1.5;">
        <h1>Invoice Intake Agent</h1>
        <p>Backend service for invoice extraction, validation, human review, and export.</p>
        <p><a href="/docs">OpenAPI docs</a> · <a href="/health">Health check</a></p>
        <p>Current: upload, PDF field extraction (OCR + DeepSeek), and deterministic validation.</p>
      </body>
    </html>
    """


@app.post("/api/validate", response_model=ValidationResult)
def validate(invoice: Invoice) -> ValidationResult:
    return validate_invoice(
        invoice,
        suppliers=load_suppliers(),
        purchase_orders=load_purchase_orders(),
        processed_invoices=load_processed_invoices(),
    )


@app.post("/api/invoices/upload", response_model=UploadResponse)
async def upload_invoice(file: UploadFile = File(...)) -> UploadResponse:
    filename = _safe_filename(file.filename, "invoice")
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise HTTPException(status_code=415, detail="Only PDF, PNG, and JPEG files are supported.")

    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File is larger than the 10 MB upload limit.")

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    file_id = uuid.uuid4().hex
    destination = UPLOAD_DIR / f"{file_id}{suffix}"
    destination.write_bytes(content)

    return UploadResponse(
        file_id=file_id,
        filename=filename,
        size_bytes=len(content),
        status="uploaded",
        message="File stored. POST the file to /api/invoices/extract to extract fields.",
    )


@app.post("/api/invoices/extract", response_model=ExtractionResponse)
async def extract_invoice(file: UploadFile = File(...)) -> ExtractionResponse:
    filename = _safe_filename(file.filename, "invoice.pdf")
    suffix = Path(filename).suffix.lower()
    if suffix != ".pdf":
        raise HTTPException(status_code=415, detail="Only PDF files are supported for extraction.")

    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File is larger than the 10 MB upload limit.")
    if not content:
        raise HTTPException(status_code=422, detail="The uploaded file is empty.")

    try:
        return await run_in_threadpool(extract_invoice_from_pdf, content, filename)
    except ExtractionError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@app.post("/api/invoices/vision-review", response_model=VisionReviewResponse)
async def vision_review_invoice(
    file: UploadFile = File(...),
    force: bool = False,
) -> VisionReviewResponse:
    """Run extraction + validation and, only when triggered, a second-pass
    vision check against the rendered invoice images.

    `force=true` requests the vision check explicitly, but the global
    VISION_REVIEW_ENABLED switch still has to be on (privacy/cost guard).
    """
    filename = _safe_filename(file.filename, "invoice.pdf")
    suffix = Path(filename).suffix.lower()
    if suffix != ".pdf":
        raise HTTPException(status_code=415, detail="Only PDF files are supported for extraction.")

    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File is larger than the 10 MB upload limit.")
    if not content:
        raise HTTPException(status_code=422, detail="The uploaded file is empty.")

    try:
        extraction, ocr_text = await run_in_threadpool(
            extract_invoice_with_text, content, filename
        )
        validation = validate_invoice(
            extraction,
            suppliers=load_suppliers(),
            purchase_orders=load_purchase_orders(),
            processed_invoices=load_processed_invoices(),
        )
        decision = decide_vision_review(validation, ocr_text=ocr_text, force=force)
        if not decision.should_review:
            return VisionReviewResponse(
                triggered=False,
                trigger_reasons=decision.reasons,
                invoice=extraction,
                validation=validation,
                vision_review=None,
            )
        review = await run_in_threadpool(review_invoice_with_vision, content, extraction)
        return VisionReviewResponse(
            triggered=True,
            trigger_reasons=decision.reasons,
            invoice=extraction,
            validation=validation,
            vision_review=review,
        )
    except ExtractionError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
