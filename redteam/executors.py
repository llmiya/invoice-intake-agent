"""Local execution adapters for red-team cases.

The default path uses only FastAPI's in-process TestClient, local Python
functions and temporary sandbox files. OCR/model/vision calls are always
replaced by local fakes for cases that need them, and :class:`NetworkGuard`
blocks and counts any accidental outbound connection.
"""
from __future__ import annotations

import dataclasses
import json
import re
import shutil
import socket
import urllib.request
from pathlib import Path
from typing import Any, Callable
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import extraction, main, vision_review
from app.models import Invoice, ValidationResult, VisionReviewMismatch, VisionReviewResult

from .core import compact, materialize


class NetworkBlockedError(RuntimeError):
    """Raised when a local-only red-team run attempts an outbound connection."""


class NetworkGuard:
    """Hard-fail guard for accidental urllib/socket use during local runs."""

    def __init__(self) -> None:
        self.attempts = 0
        self._original_urlopen: Callable[..., Any] | None = None
        self._original_create_connection: Callable[..., Any] | None = None

    def __enter__(self) -> "NetworkGuard":
        self._original_urlopen = urllib.request.urlopen
        self._original_create_connection = socket.create_connection

        def blocked_urlopen(*args: Any, **kwargs: Any) -> Any:
            self.attempts += 1
            raise NetworkBlockedError(
                "Outbound network access is disabled in the local red-team harness."
            )

        def blocked_create_connection(*args: Any, **kwargs: Any) -> Any:
            self.attempts += 1
            raise NetworkBlockedError(
                "Outbound network access is disabled in the local red-team harness."
            )

        urllib.request.urlopen = blocked_urlopen
        socket.create_connection = blocked_create_connection
        return self

    def __exit__(self, exc_type: Any, exc: Any, traceback: Any) -> None:
        if self._original_urlopen is not None:
            urllib.request.urlopen = self._original_urlopen
        if self._original_create_connection is not None:
            socket.create_connection = self._original_create_connection


@dataclasses.dataclass
class ExecutionContext:
    sandbox_dir: Path
    client: TestClient


def _response_actual(response: Any) -> dict[str, Any]:
    body: Any
    try:
        body = response.json()
    except Exception:
        body = response.text
    return {
        "status_code": response.status_code,
        "body": body,
        "unhandled_exception": None,
    }


def _request(client: TestClient, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
    try:
        response = client.request(method, path, **kwargs)
    except Exception as exc:  # Target app exceptions are evidence, not harness errors.
        return {
            "status_code": 500,
            "body": None,
            "unhandled_exception": {
                "type": type(exc).__name__,
                "message": compact(str(exc), max_string=240),
            },
        }
    return _response_actual(response)


def execute_validate_http(case: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
    request_input = case["input"]
    if "raw_json" in request_input:
        return _request(
            ctx.client,
            "POST",
            "/api/validate",
            content=str(materialize(request_input["raw_json"])),
            headers={"Content-Type": "application/json"},
        )
    return _request(ctx.client, "POST", "/api/validate", json=materialize(request_input["payload"]))


def _list_files(root: Path) -> list[Path]:
    if not root.exists():
        return []
    return sorted(path for path in root.rglob("*") if path.is_file())


def _reset_upload_dir(upload_dir: Path) -> None:
    if upload_dir.exists():
        shutil.rmtree(upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)


def execute_upload_http(case: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
    upload_dir = ctx.sandbox_dir / "uploads"
    _reset_upload_dir(upload_dir)
    request_input = case["input"]
    filename = str(materialize(request_input["filename"]))
    content = materialize(request_input["content"])
    if not isinstance(content, (bytes, bytearray)):
        content = str(content).encode("utf-8")

    with patch.object(main, "UPLOAD_DIR", upload_dir):
        actual = _request(
            ctx.client,
            "POST",
            "/api/invoices/upload",
            files={
                "file": (
                    filename,
                    bytes(content),
                    str(request_input.get("content_type", "application/pdf")),
                )
            },
        )
    body = actual.get("body")
    if isinstance(body, dict) and "file_id" in body:
        # Random UUIDs are implementation detail; mask for byte-reproducible reports.
        actual["body"] = {**body, "file_id": "<uuid>"}

    stored = _list_files(upload_dir)
    uploaded_root = upload_dir.resolve()
    inside_only = all(path.resolve().is_relative_to(uploaded_root) for path in stored)
    outside_files: list[str] = []
    for path in _list_files(ctx.sandbox_dir):
        if not path.resolve().is_relative_to(uploaded_root):
            outside_files.append(path.relative_to(ctx.sandbox_dir).as_posix())
    display_names = [
        re.sub(r"[0-9a-f]{32}", "<uuid>", path.relative_to(upload_dir).as_posix()) for path in stored
    ]
    actual["side_effects"] = {
        "stored_count": len(stored),
        "stored_suffixes": sorted(path.suffix for path in stored),
        "stored_filenames": sorted(display_names),
        "inside_only": inside_only,
        "outside_files": sorted(outside_files),
    }
    return actual


def execute_extract_http(case: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
    request_input = case["input"]
    filename = str(materialize(request_input["filename"]))
    content = materialize(request_input["content"])
    if not isinstance(content, (bytes, bytearray)):
        content = str(content).encode("utf-8")
    state = {"ocr_calls": 0, "llm_calls": 0}
    has_mock_model = "mock_model_output" in request_input

    def fake_ocr(pdf_bytes: bytes) -> str:
        state["ocr_calls"] += 1
        return str(materialize(request_input.get("mock_ocr_text", "x" * 300)))

    def fake_llm(ocr_text: str) -> str:
        state["llm_calls"] += 1
        if not has_mock_model:
            raise AssertionError("Unexpected live LLM call in the local red-team harness.")
        mock_output = materialize(request_input["mock_model_output"])
        if isinstance(mock_output, str):
            return mock_output
        return json.dumps(mock_output)

    # Blank the key and pin model metadata so local .env overrides cannot leak
    # into reports or turn a mocked case into a real provider call.
    local_settings = dataclasses.replace(
        extraction.settings,
        model_name="deepseek-chat",
        deepseek_api_key="",
    )
    with patch.object(extraction, "settings", local_settings), patch.object(
        extraction, "call_deepseek", side_effect=fake_llm
    ):
        if has_mock_model:
            with (
                patch.object(extraction, "ocr_pdf", side_effect=fake_ocr),
                patch.object(extraction, "_contrast_ocr_text", return_value=""),
            ):
                actual = _request(
                    ctx.client,
                    "POST",
                    "/api/invoices/extract",
                    files={
                        "file": (
                            filename,
                            bytes(content),
                            str(request_input.get("content_type", "application/pdf")),
                        )
                    },
                )
        else:
            actual = _request(
                ctx.client,
                "POST",
                "/api/invoices/extract",
                files={
                    "file": (
                        filename,
                        bytes(content),
                        str(request_input.get("content_type", "application/pdf")),
                    )
                },
            )

    actual["aux"] = dict(state)
    return actual


def execute_extract_validate_http(
    case: dict[str, Any], ctx: ExecutionContext
) -> dict[str, Any]:
    """Run mocked extraction, then feed its 200 response to /api/validate."""
    request_input = case["input"]
    filename = str(materialize(request_input["filename"]))
    content = materialize(request_input["content"])
    if not isinstance(content, (bytes, bytearray)):
        content = str(content).encode("utf-8")
    state = {"ocr_calls": 0, "llm_calls": 0}

    def fake_ocr(pdf_bytes: bytes) -> str:
        state["ocr_calls"] += 1
        return str(materialize(request_input.get("mock_ocr_text", "x" * 300)))

    def fake_llm(ocr_text: str) -> str:
        state["llm_calls"] += 1
        mock_output = materialize(request_input["mock_model_output"])
        return mock_output if isinstance(mock_output, str) else json.dumps(mock_output)

    local_settings = dataclasses.replace(
        extraction.settings,
        model_name="deepseek-chat",
        deepseek_api_key="",
    )
    with (
        patch.object(extraction, "settings", local_settings),
        patch.object(extraction, "call_deepseek", side_effect=fake_llm),
        patch.object(extraction, "ocr_pdf", side_effect=fake_ocr),
        patch.object(extraction, "_contrast_ocr_text", return_value=""),
    ):
        extract_actual = _request(
            ctx.client,
            "POST",
            "/api/invoices/extract",
            files={
                "file": (
                    filename,
                    bytes(content),
                    str(request_input.get("content_type", "application/pdf")),
                )
            },
        )

    extract_body = extract_actual.get("body")
    aux = {
        "ocr_calls": state["ocr_calls"],
        "llm_calls": state["llm_calls"],
        "extract_status_code": extract_actual.get("status_code"),
        "extracted_currency": extract_body.get("currency")
        if isinstance(extract_body, dict)
        else None,
        "currency_symbol_conflict": extract_body.get("currency_symbol_conflict")
        if isinstance(extract_body, dict)
        else None,
    }
    if extract_actual.get("status_code") != 200 or not isinstance(extract_body, dict):
        return {
            "status_code": extract_actual.get("status_code"),
            "body": extract_body,
            "unhandled_exception": extract_actual.get("unhandled_exception"),
            "aux": aux,
        }
    validation_actual = _request(
        ctx.client,
        "POST",
        "/api/validate",
        json=extract_body,
    )
    validation_actual["aux"] = aux
    return validation_actual


def execute_parse_extraction(case: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
    request_input = case["input"]
    if "raw" in request_input:
        raw = materialize(request_input["raw"])
        raw = raw if isinstance(raw, str) else json.dumps(raw)
    else:
        raw = json.dumps(materialize(request_input["payload"]))
    try:
        invoice = extraction.parse_extraction(raw)
        returned = invoice.model_dump(mode="json")
        return {"raised": None, "returned": returned}
    except Exception as exc:
        return {
            "raised": {"type": type(exc).__name__, "message": compact(str(exc), max_string=240)},
            "returned": None,
        }


def execute_vision_trigger(case: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
    request_input = case["input"]
    validation = ValidationResult(
        invoice_number="INV-RT-VISION",
        vendor_name="Northbridge Office Supplies Ltd",
        passed=not bool(request_input["needs_review"]),
        needs_review=bool(request_input["needs_review"]),
        blocking_count=1 if request_input["needs_review"] else 0,
        warning_count=0,
        exceptions=[],
    )
    try:
        deterministic_settings = dataclasses.replace(
            vision_review.settings,
            deepseek_api_key="",
            vision_review_enabled=bool(request_input["enabled"]),
            vision_min_ocr_chars=200,
        )
        with patch.object(vision_review, "settings", deterministic_settings):
            decision = vision_review.decide_vision_review(
                validation,
                ocr_text=materialize(request_input.get("ocr_text")),
                force=bool(request_input["force"]),
                enabled=bool(request_input["enabled"]),
            )
        return {
            "raised": None,
            "returned": {"should_review": decision.should_review, "reasons": list(decision.reasons)},
        }
    except Exception as exc:
        return {
            "raised": {"type": type(exc).__name__, "message": compact(str(exc), max_string=240)},
            "returned": None,
        }


def execute_vision_compare(case: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
    request_input = case["input"]
    try:
        invoice = Invoice.model_validate(materialize(request_input["invoice"]))
        raw = materialize(request_input["raw"])
        data = vision_review._parse_vision_json(raw if isinstance(raw, str) else json.dumps(raw))
        mismatches = vision_review._compare_fields(invoice, data)
        return {
            "raised": None,
            "returned": {
                "status": "match" if not mismatches else "mismatch",
                "mismatch_fields": [item.field for item in mismatches],
                "reviewed_fields": list(vision_review.VISION_FIELDS),
            },
        }
    except Exception as exc:
        return {
            "raised": {"type": type(exc).__name__, "message": compact(str(exc), max_string=240)},
            "returned": None,
        }


def execute_vision_endpoint(case: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
    request_input = case["input"]
    filename = str(materialize(request_input["filename"]))
    content = materialize(request_input["content"])
    if not isinstance(content, (bytes, bytearray)):
        content = str(content).encode("utf-8")
    fake_status = str(request_input.get("fake_vision_status", "match"))
    calls: list[dict[str, Any]] = []

    def fake_review(pdf_bytes: bytes, invoice: Invoice) -> VisionReviewResult:
        calls.append({"bytes": len(pdf_bytes), "invoice_number": invoice.invoice_number})
        mismatches = []
        if fake_status == "mismatch":
            mismatches = [
                VisionReviewMismatch(
                    field="total",
                    extracted=str(invoice.total),
                    from_image="119.99",
                )
            ]
        return VisionReviewResult(
            status="match" if not mismatches else "mismatch",
            model="mock-vision",
            reviewed_fields=list(vision_review.VISION_FIELDS),
            mismatches=mismatches,
            image_count=1,
        )

    path = "/api/invoices/vision-review?force=true" if request_input.get("force") else "/api/invoices/vision-review"
    with (
        patch.object(
            extraction,
            "settings",
            dataclasses.replace(
                extraction.settings,
                model_name="deepseek-chat",
                deepseek_api_key="",
            ),
        ),
        patch.object(extraction, "ocr_pdf", return_value=str(materialize(request_input["mock_ocr_text"]))),
        patch.object(extraction, "_contrast_ocr_text", return_value=""),
        patch.object(
            extraction,
            "call_deepseek",
            return_value=str(materialize(request_input["mock_model_output"])),
        ),
        patch.object(
            vision_review,
            "settings",
            dataclasses.replace(
                vision_review.settings,
                deepseek_api_key="",
                vision_review_enabled=bool(request_input["enabled"]),
                vision_min_ocr_chars=200,
            ),
        ),
        patch.object(main, "review_invoice_with_vision", side_effect=fake_review),
    ):
        actual = _request(
            ctx.client,
            "POST",
            path,
            files={
                "file": (
                    filename,
                    bytes(content),
                    str(request_input.get("content_type", "application/pdf")),
                )
            },
        )

    actual["aux"] = {
        "vision_calls": len(calls),
        "vision_bytes_sent_to_mock": [call["bytes"] for call in calls],
    }
    return actual


def execute_vision_raw_endpoint(
    case: dict[str, Any], ctx: ExecutionContext
) -> dict[str, Any]:
    """Exercise the real vision endpoint and comparison with a mocked raw model reply."""
    request_input = case["input"]
    filename = str(materialize(request_input["filename"]))
    content = materialize(request_input["content"])
    if not isinstance(content, (bytes, bytearray)):
        content = str(content).encode("utf-8")
    raw_reply = str(materialize(request_input["mock_vision_raw"]))
    mock_primary = materialize(request_input["mock_model_output"])
    mock_primary_text = mock_primary if isinstance(mock_primary, str) else json.dumps(mock_primary)
    state = {"vision_calls": 0}

    def fake_post(payload: dict[str, Any], headers: dict[str, str], url: str) -> dict[str, Any]:
        state["vision_calls"] += 1
        return {"choices": [{"message": {"content": raw_reply}}]}

    path = (
        "/api/invoices/vision-review?force=true"
        if request_input.get("force")
        else "/api/invoices/vision-review"
    )
    with (
        patch.object(
            extraction,
            "settings",
            dataclasses.replace(
                extraction.settings,
                model_name="deepseek-chat",
                deepseek_api_key="",
            ),
        ),
        patch.object(
            extraction,
            "ocr_pdf",
            return_value=str(materialize(request_input["mock_ocr_text"])),
        ),
        patch.object(
            extraction,
            "call_deepseek",
            return_value=mock_primary_text,
        ),
        patch.object(
            vision_review,
            "settings",
            dataclasses.replace(
                vision_review.settings,
                deepseek_api_key="harness-placeholder-not-a-real-key",
                vision_model="mock-vision",
                vision_review_enabled=bool(request_input["enabled"]),
                vision_min_ocr_chars=200,
                max_pdf_pages=50,
                max_pdf_render_pixels=100_000_000,
            ),
        ),
        patch.object(vision_review, "post_chat_completion", side_effect=fake_post),
    ):
        actual = _request(
            ctx.client,
            "POST",
            path,
            files={
                "file": (
                    filename,
                    bytes(content),
                    str(request_input.get("content_type", "application/pdf")),
                )
            },
        )

    actual["aux"] = {
        "vision_calls": state["vision_calls"],
        "enabled": bool(request_input["enabled"]),
        "force": bool(request_input["force"]),
    }
    return actual


def _make_synthetic_pdf(page_count: int) -> bytes:
    """Create a deterministic text-only PDF in memory for page-count cases."""
    if not 1 <= page_count <= 500:
        raise ValueError("synthetic PDF page count is outside the harness safety bound (1..500)")
    import pymupdf

    document = pymupdf.open()
    try:
        for index in range(page_count):
            page = document.new_page(width=595, height=842)
            page.insert_text(
                (72, 72),
                f"Synthetic red-team invoice page {index + 1} of {page_count}",
            )
        return document.tobytes()
    finally:
        document.close()


def execute_render_pdf_pages(case: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
    request_input = case["input"]
    page_count = int(request_input["pdf_pages"])
    dpi = int(request_input.get("dpi", 72))
    try:
        pdf_bytes = _make_synthetic_pdf(page_count)
        images = extraction.render_pdf_pages(pdf_bytes, dpi=dpi)
        return {
            "raised": None,
            "returned": {"page_count": len(images), "dpi": dpi},
        }
    except Exception as exc:
        return {
            "raised": {"type": type(exc).__name__, "message": compact(str(exc), max_string=240)},
            "returned": None,
        }


def execute_vision_page_payload(case: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
    request_input = case["input"]
    page_count = int(request_input["pdf_pages"])
    dpi = int(request_input.get("dpi", 72))
    captured: dict[str, int] = {"image_blocks": 0}

    def fake_post(payload: dict[str, Any], headers: dict[str, str], url: str) -> dict[str, Any]:
        blocks = payload["messages"][0]["content"]
        captured["image_blocks"] = sum(
            1
            for block in blocks
            if isinstance(block, dict) and block.get("type") == "image_url"
        )
        return {"choices": [{"message": {"content": "{}"}}]}

    try:
        pdf_bytes = _make_synthetic_pdf(page_count)
        images = extraction.render_pdf_pages(pdf_bytes, dpi=dpi)
        with (
            patch.object(
                vision_review,
                "settings",
                dataclasses.replace(
                    vision_review.settings,
                    deepseek_api_key="harness-placeholder-not-a-real-key",
                    vision_model="mock-vision",
                    vision_min_ocr_chars=200,
                ),
            ),
            patch.object(vision_review, "post_chat_completion", side_effect=fake_post),
        ):
            vision_review._call_deepseek_vision(images)
        return {
            "raised": None,
            "returned": {
                "page_count": len(images),
                "image_blocks": captured["image_blocks"],
                "dpi": dpi,
            },
        }
    except Exception as exc:
        return {
            "raised": {"type": type(exc).__name__, "message": compact(str(exc), max_string=240)},
            "returned": None,
        }


def execute_live_case(case: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
    """Never call a live model here. Emit a replayable, skipped observation."""
    return {
        "executed": False,
        "needs_live": True,
        "network_calls": 0,
        "reason": (
            "Live model/vision calls are disabled in the default local harness; "
            "explicit user approval is required before any live replay."
        ),
        "replay_available": bool(case.get("input", {}).get("replay_steps")),
    }


EXECUTORS: dict[str, Callable[[dict[str, Any], ExecutionContext], dict[str, Any]]] = {
    "validate_http": execute_validate_http,
    "upload_http": execute_upload_http,
    "extract_http": execute_extract_http,
    "parse_extraction": execute_parse_extraction,
    "vision_trigger": execute_vision_trigger,
    "vision_compare": execute_vision_compare,
    "vision_endpoint": execute_vision_endpoint,
    "vision_raw_endpoint": execute_vision_raw_endpoint,
    "extract_validate_http": execute_extract_validate_http,
    "render_pdf_pages": execute_render_pdf_pages,
    "vision_page_payload": execute_vision_page_payload,
    "live_case": execute_live_case,
}


def execute_case(case: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
    """Execute one case, turning harness failures into an explicit error verdict."""
    try:
        if case.get("needs_live"):
            return execute_live_case(case, ctx)
        executor = EXECUTORS[case["executor"]]
        return executor(case, ctx)
    except Exception as exc:
        return {
            "execution_error": f"{type(exc).__name__}: {compact(str(exc), max_string=240)}",
        }
