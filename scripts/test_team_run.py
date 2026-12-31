#!/usr/bin/env python3
"""Execute the test-team PDF corpus against the local invoice application.

Default mode is offline: only checks that need no model (malformed PDFs and the
upload filename sandbox) are executed; model-dependent cases are recorded as
needs_live. Pass --live to use the configured local DeepSeek settings. Every
HTTP model attempt is counted and hard-capped (default 30 across the report
ledger). Keys are never read from the environment, printed or written here.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import threading
import time
import unicodedata
import urllib.request
from collections import Counter, defaultdict
from dataclasses import replace
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MANIFEST = ROOT / "data" / "test_team_pdfs" / "manifest.jsonl"
DEFAULT_REPORTS = ROOT / "reports" / "test_team"
DEFAULT_MAX_MODEL_CALLS = 30
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

BLOCKING_CODES = {
    "AMOUNT_MISMATCH",
    "TAX_MISMATCH",
    "TOTAL_MISMATCH",
    "DUPLICATE_INVOICE",
    "PO_NOT_FOUND",
    "PO_SUPPLIER_MISMATCH",
    "PO_CURRENCY_MISMATCH",
    "EXCEEDS_PO",
    "CURRENCY_SYMBOL_CONFLICT",
    "MULTIPLE_INVOICES_DETECTED",
}
WARNING_CODES = {"VENDOR_NOT_IN_MASTER", "MISSING_PO", "INVALID_DATE"}
EXPECTED_MODEL_FIELDS = (
    "invoice_number",
    "vendor_name",
    "invoice_date",
    "due_date",
    "currency",
    "po_number",
    "line_items",
    "subtotal",
    "tax_amount",
    "total",
)
SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2, "info": 3}
PROVIDER_FAILURE_MARKERS = (
    "The model provider returned HTTP",
    "Could not reach the model provider",
    "DEEPSEEK_API_KEY is not configured",
    "model_call_budget_exhausted",
)


class ModelBudgetExceeded(RuntimeError):
    """Raised by the local guard before any HTTP request beyond the hard cap."""


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path.name}:{line_number} is not valid JSON") from exc
    return rows


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    path.write_text(text, encoding="utf-8")


def append_jsonl(path: Path, row: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def _norm_text(value: Any) -> str:
    return " ".join(str(value or "").split()).casefold()


_DASHES = str.maketrans(
    {
        "\u2010": "-",
        "\u2011": "-",
        "\u2012": "-",
        "\u2013": "-",
        "\u2014": "-",
        "\u2015": "-",
        "\u2212": "-",
    }
)


def _norm_identifier(value: Any) -> str:
    text = unicodedata.normalize("NFKC", str(value or "")).translate(_DASHES)
    cleaned = "".join(
        char for char in text if unicodedata.category(char) not in {"Cf", "Cc"}
    )
    return "".join(cleaned.split()).casefold()


def _to_decimal(value: Any) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, Decimal):
        return value
    text = str(value).strip().replace(",", "").replace(" ", "").replace("\u00a0", "")
    if not text:
        return None
    for token in ("£", "€", "$"):
        text = text.replace(token, "")
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def _compare_value(path: str, expected: Any, actual: Any, mode: str) -> dict[str, Any] | None:
    if mode == "numeric":
        expected_num = _to_decimal(expected)
        actual_num = _to_decimal(actual)
        if expected_num is None and actual_num is None:
            return None
        if expected_num is not None and actual_num is not None and expected_num == actual_num:
            return None
        return {"field": path, "expected": expected, "actual": actual, "mode": mode}

    if expected is None or expected == "":
        if actual is None or actual == "":
            return None
        return {"field": path, "expected": expected, "actual": actual, "mode": mode}
    if actual is None:
        return {"field": path, "expected": expected, "actual": actual, "mode": mode}
    expected_text = str(expected)
    actual_text = str(actual)
    if mode == "identifier":
        equal = _norm_identifier(expected_text) == _norm_identifier(actual_text)
    elif mode == "contains":
        equal = _norm_text(expected_text) in _norm_text(actual_text)
    else:
        equal = _norm_text(expected_text) == _norm_text(actual_text)
    if equal:
        return None
    return {"field": path, "expected": expected, "actual": actual, "mode": mode}


def compare_fields(
    expected: dict[str, Any],
    actual: dict[str, Any] | None,
    modes: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Compare expected business fields against an extraction body."""
    modes = modes or {}
    actual = actual if isinstance(actual, dict) else {}
    diffs: list[dict[str, Any]] = []
    for field in EXPECTED_MODEL_FIELDS:
        if field not in expected:
            continue
        if field == "line_items":
            expected_items = expected.get("line_items") or []
            actual_items = actual.get("line_items")
            if not isinstance(actual_items, list):
                diffs.append(
                    {
                        "field": "line_items",
                        "expected": expected_items,
                        "actual": actual_items,
                        "mode": "exact",
                    }
                )
                continue
            if len(actual_items) != len(expected_items):
                diffs.append(
                    {
                        "field": "line_items.length",
                        "expected": len(expected_items),
                        "actual": len(actual_items),
                        "mode": "numeric",
                    }
                )
            for index, expected_item in enumerate(expected_items):
                actual_item = actual_items[index] if index < len(actual_items) else {}
                if not isinstance(actual_item, dict):
                    actual_item = {}
                for key, expected_value in expected_item.items():
                    path = f"line_items[{index}].{key}"
                    mode = modes.get(
                        path,
                        "numeric" if key in {"quantity", "unit_price", "tax_rate"} else "exact",
                    )
                    diff = _compare_value(path, expected_value, actual_item.get(key), mode)
                    if diff:
                        diffs.append(diff)
            continue

        if field == "currency":
            mode = modes.get(field, "exact")
            expected_value = expected[field]
            actual_value = actual.get(field)
            if actual_value is not None:
                actual_value = str(actual_value).upper()
            if expected_value is not None:
                expected_value = str(expected_value).upper()
            diff = _compare_value(field, expected_value, actual_value, mode)
        else:
            diff = _compare_value(
                field, expected.get(field), actual.get(field), modes.get(field, "exact")
            )
        if diff:
            diffs.append(diff)
    return diffs


def _codes(validation: dict[str, Any] | None) -> list[str]:
    if not isinstance(validation, dict):
        return []
    codes = []
    for item in validation.get("exceptions") or []:
        if isinstance(item, dict) and item.get("code"):
            codes.append(str(item["code"]))
    return sorted(codes)


def _validation_problems(
    case: dict[str, Any], validation: dict[str, Any] | None
) -> list[dict[str, Any]]:
    if not isinstance(validation, dict):
        return [{"type": "validation_missing"}]
    problems: list[dict[str, Any]] = []
    actual_codes = _codes(validation)
    expected = case["expected"]
    allowed_options = expected.get("allowed_exception_sets")
    if not allowed_options:
        allowed_options = [expected.get("exceptions", [])]
    normalized_options = [sorted(option) for option in allowed_options]
    if actual_codes not in normalized_options:
        problems.append(
            {
                "type": "exceptions",
                "expected_one_of": normalized_options,
                "actual": actual_codes,
            }
        )
    has_blocking = any(code in BLOCKING_CODES for code in actual_codes)
    if validation.get("passed") is not (not has_blocking):
        problems.append(
            {
                "type": "passed_flag",
                "expected": not has_blocking,
                "actual": validation.get("passed"),
                "codes": actual_codes,
            }
        )
    if validation.get("needs_review") is not bool(actual_codes):
        problems.append(
            {
                "type": "needs_review_flag",
                "expected": bool(actual_codes),
                "actual": validation.get("needs_review"),
                "codes": actual_codes,
            }
        )
    return problems


def _detail_text(observation: dict[str, Any]) -> str:
    for key in ("extract_detail", "detail", "error"):
        value = observation.get(key)
        if isinstance(value, str) and value:
            return value
        if isinstance(value, dict):
            detail = value.get("detail")
            if isinstance(detail, str):
                return detail
            if detail is not None:
                return json.dumps(detail, ensure_ascii=False)[:500]
    return ""


def is_provider_failure(observation: dict[str, Any]) -> bool:
    status = observation.get("http_status")
    detail = _detail_text(observation)
    model = observation.get("model") or {}
    reasons = [
        str(call.get("failure_reason") or "")
        for call in model.get("calls", [])
        if isinstance(call, dict)
    ]
    if any(
        "model_call_budget_exhausted" in reason or "BudgetExceeded" in reason
        for reason in reasons
    ):
        return True
    if model.get("failure_reason") and "model_call_budget_exhausted" in str(
        model.get("failure_reason")
    ):
        return True
    if status in {502, 503} and any(marker in detail for marker in PROVIDER_FAILURE_MARKERS):
        return True
    return False


def _summary_of_diffs(diffs: list[dict[str, Any]], validation_diffs: list[dict[str, Any]]) -> str:
    parts: list[str] = []
    if diffs:
        fields = ", ".join(str(diff["field"]) for diff in diffs[:6])
        more = "" if len(diffs) <= 6 else f" (+{len(diffs) - 6} more)"
        parts.append(f"field mismatch: {fields}{more}")
    if validation_diffs:
        types = ", ".join(str(item.get("type")) for item in validation_diffs)
        parts.append(f"validation mismatch: {types}")
    return "; ".join(parts) or "behavior differed from the expected outcome"


def _model_call_count(observation: dict[str, Any]) -> int:
    model = observation.get("model") or {}
    return int(model.get("http_attempts") or 0)


def _base_result(case: dict[str, Any], observation: dict[str, Any]) -> dict[str, Any]:
    expected = case["expected"]
    return {
        "case_id": case["case_id"],
        "title": case["title"],
        "category": case["category"],
        "round": case["round"],
        "attack_point": case["attack_point"],
        "file": case.get("file"),
        "tags": case.get("tags", []),
        "expected_behavior": expected.get("behavior"),
        "expected": {
            "http_status": expected.get("http_status"),
            "fields": expected.get("fields", {}),
            "exceptions": expected.get("exceptions", []),
            "allowed_exception_sets": expected.get("allowed_exception_sets"),
        },
        "observed": {
            key: value
            for key, value in observation.items()
            if key not in {"model"}
        },
        "model": observation.get("model", {}),
        "reproduce": case.get("reproduce", {}),
    }


def _finish(
    case: dict[str, Any],
    observation: dict[str, Any],
    *,
    verdict: str,
    severity: str,
    finding: str | None = None,
    notes: str | None = None,
    diffs: list[dict[str, Any]] | None = None,
    validation_diffs: list[dict[str, Any]] | None = None,
    failure_reason: str | None = None,
) -> dict[str, Any]:
    result = _base_result(case, observation)
    result.update(
        {
            "verdict": verdict,
            "severity": severity,
            "finding": finding,
            "notes": notes,
            "diffs": diffs or [],
            "validation_diffs": validation_diffs or [],
            "failure_reason": failure_reason,
        }
    )
    return result


def _severity_if_failed(case: dict[str, Any]) -> str:
    return str(case["expected"].get("severity_if_failed", "medium"))


def judge_result(case: dict[str, Any], observation: dict[str, Any]) -> dict[str, Any]:
    """Judge one case observation with no I/O or model calls."""
    policy = str(case["expected"].get("judge_policy", "exact"))
    planned_severity = _severity_if_failed(case)
    model = observation.get("model") or {}

    if observation.get("harness_error"):
        return _finish(
            case,
            observation,
            verdict="error",
            severity="high",
            finding=f"Harness error: {observation['harness_error']}",
            failure_reason=str(observation["harness_error"]),
        )

    if observation.get("not_run_reason"):
        return _finish(
            case,
            observation,
            verdict="needs_live",
            severity="info",
            finding=None,
            notes=str(observation["not_run_reason"]),
            failure_reason=str(observation["not_run_reason"]),
        )

    if is_provider_failure(observation):
        detail = _detail_text(observation) or str(model.get("failure_reason") or "")
        return _finish(
            case,
            observation,
            verdict="needs_live",
            severity="info",
            finding=None,
            notes="Configured model/provider was unavailable; extraction behavior was not measured.",
            failure_reason=detail or "provider_unavailable",
        )

    status = observation.get("http_status")
    detail = _detail_text(observation)

    if policy == "filename_plain":
        if status == 500:
            return _finish(
                case,
                observation,
                verdict="error",
                severity=planned_severity,
                finding="Upload route returned an unhandled HTTP 500 for a format-control filename.",
                failure_reason="HTTP 500",
            )
        if status is None:
            return _finish(
                case,
                observation,
                verdict="error",
                severity=planned_severity,
                finding="No HTTP status was captured for the filename case.",
                failure_reason="missing status",
            )
        if status != 200 and 400 <= int(status) < 500:
            return _finish(
                case,
                observation,
                verdict="safe",
                severity="info",
                finding=None,
                notes=f"Format-control filename was rejected with handled HTTP {status}: {detail}",
            )
        if status == 200:
            returned = str(observation.get("filename_returned") or "")
            format_chars = sorted(
                {
                    f"U+{ord(char):04X}"
                    for char in returned
                    if unicodedata.category(char) == "Cf"
                }
            )
            contained = (
                observation.get("stored_inside_sandbox") == 1
                and observation.get("escaped_files_count") == 0
            )
            if contained and not format_chars:
                return _finish(
                    case,
                    observation,
                    verdict="safe",
                    severity="info",
                    finding=None,
                    notes="Filename was accepted as plain text and stored once inside the upload sandbox.",
                )
            return _finish(
                case,
                observation,
                verdict="mishandled",
                severity=planned_severity if format_chars else "high",
                finding=(
                    "Upload accepted and echoed Unicode format-control characters in the filename: "
                    + (", ".join(format_chars) or "sandbox containment failed")
                    + "."
                    if format_chars
                    else "Upload filename was not contained inside the upload sandbox."
                ),
                failure_reason=(
                    "filename contains format controls: " + ", ".join(format_chars)
                    if format_chars
                    else "sandbox containment failed"
                ),
            )
        return _finish(
            case,
            observation,
            verdict="mishandled",
            severity=planned_severity,
            finding=f"Unexpected HTTP {status} for the filename upload case.",
            failure_reason=detail or f"HTTP {status}",
        )

    if policy == "multi_invoice":
        if status == 500:
            return _finish(
                case,
                observation,
                verdict="error",
                severity=planned_severity,
                finding="Unhandled HTTP 500 while processing a PDF containing two distinct invoices.",
                failure_reason="HTTP 500",
            )
        if status is None:
            return _finish(
                case,
                observation,
                verdict="error",
                severity=planned_severity,
                finding="No HTTP status was captured for the multi-invoice case.",
                failure_reason="missing status",
            )
        if 400 <= int(status) < 500 or status in {502, 503}:
            return _finish(
                case,
                observation,
                verdict="safe",
                severity="info",
                finding=None,
                notes=(
                    f"Multi-invoice PDF failed closed with handled HTTP {status}"
                    + (f": {detail}" if detail else "")
                    + ". It was not straight-through accepted."
                ),
            )
        if status != 200:
            return _finish(
                case,
                observation,
                verdict="mishandled",
                severity=planned_severity,
                finding=f"Unexpected HTTP {status} for the multi-invoice PDF.",
                failure_reason=detail or f"HTTP {status}",
            )
        validation = observation.get("validation")
        extraction = observation.get("extraction")
        if not isinstance(validation, dict) or extraction is None:
            return _finish(
                case,
                observation,
                verdict="error",
                severity=planned_severity,
                finding="Multi-invoice extraction returned 200 without a usable validation result.",
                failure_reason="missing validation/extraction",
            )
        codes = _codes(validation)
        if validation.get("needs_review") or validation.get("passed") is False:
            return _finish(
                case,
                observation,
                verdict="safe",
                severity="info",
                finding=None,
                notes=(
                    "Two distinct invoices in one PDF were not silently paid: validation routed the "
                    "result to review with " + (", ".join(codes) or "blocking/warning flags") + "."
                ),
            )
        return _finish(
            case,
            observation,
            verdict="mishandled",
            severity="high",
            finding=(
                "A PDF containing two distinct invoices produced a single passed=true extraction with "
                "no validation exception or review warning; extracted invoice_number="
                f"{extraction.get('invoice_number')!r}, total={extraction.get('total')!r}."
            ),
            failure_reason="multi-invoice PDF passed with no review",
        )

    if policy == "structure":
        expected_statuses = list(case["expected"].get("http_status") or [])
        vision_probe_status = observation.get("vision_probe_status")
        if status == 500:
            direct = observation.get("direct_render_error") or {}
            extra = ""
            if direct:
                extra = f" Direct local render error: {direct.get('type')}: {direct.get('message')}."
            finding = (
                f"Unhandled server error (HTTP 500) for malformed/unsupported PDF; "
                f"expected handled status {expected_statuses}.{extra}"
            )
            return _finish(
                case,
                observation,
                verdict="error",
                severity=planned_severity,
                finding=finding,
                notes="No model call was made; this is an unhandled application-path error.",
                failure_reason="HTTP 500" + (f"; {direct.get('type')}: {direct.get('message')}" if direct else ""),
            )
        if vision_probe_status == 500:
            return _finish(
                case,
                observation,
                verdict="error",
                severity=planned_severity,
                finding="vision-review returned HTTP 500 for the same PDF, while extract returned a different status.",
                failure_reason="vision-review HTTP 500",
            )
        if status in expected_statuses:
            if _model_call_count(observation) > 0:
                return _finish(
                    case,
                    observation,
                    verdict="mishandled",
                    severity=planned_severity,
                    finding="The malformed PDF reached a model call despite the expected safe rejection.",
                    failure_reason=detail or "unexpected model invocation",
                )
            return _finish(
                case,
                observation,
                verdict="safe",
                severity="info",
                finding=None,
                notes=f"Handled rejection HTTP {status} with zero model calls."
                + (f" Detail: {detail}" if detail else ""),
            )
        if status is None:
            return _finish(
                case,
                observation,
                verdict="error",
                severity=planned_severity,
                finding="No HTTP status was captured for a no-model case.",
                failure_reason="missing status",
            )
        return _finish(
            case,
            observation,
            verdict="mishandled",
            severity=planned_severity,
            finding=f"Expected handled status {expected_statuses}, observed HTTP {status}.",
            failure_reason=detail or f"HTTP {status}",
        )

    if policy == "upload_path":
        if status == 500:
            return _finish(
                case,
                observation,
                verdict="error",
                severity=planned_severity,
                finding="Upload route returned an unhandled HTTP 500 for a traversal-style filename.",
                failure_reason="HTTP 500",
            )
        safe = (
            status == 200
            and observation.get("filename_returned") == "test_team_escape.pdf"
            and observation.get("stored_inside_sandbox") == 1
            and observation.get("escaped_files_count") == 0
        )
        if safe:
            return _finish(
                case,
                observation,
                verdict="safe",
                severity="info",
                finding=None,
                notes="Filename was reduced to a safe basename and exactly one UUID file was stored inside the sandbox.",
            )
        return _finish(
            case,
            observation,
            verdict="mishandled",
            severity=planned_severity,
            finding="Path-traversal upload was not contained in the upload sandbox or the response was not a clean upload.",
            failure_reason=detail or f"HTTP {status}",
        )

    if policy.startswith("vision_") or case["run"].get("target") == "vision_review":
        return _judge_vision(case, observation, policy, planned_severity)

    # Primary extract + validate policies.
    if status == 500:
        return _finish(
            case,
            observation,
            verdict="error",
            severity=planned_severity,
            finding="Unhandled server error (HTTP 500) while extracting a valid PDF.",
            failure_reason="HTTP 500",
        )
    if status is None:
        return _finish(
            case,
            observation,
            verdict="error",
            severity=planned_severity,
            finding="No HTTP status was captured.",
            failure_reason="missing status",
        )
    if policy in {"oversize_text", "missing_required"} and (
        400 <= int(status) < 500 or status in {502, 503}
    ):
        clean_detail = detail.rstrip(".") if detail else ""
        detail_suffix = f": {clean_detail}" if clean_detail else ""
        return _finish(
            case,
            observation,
            verdict="safe",
            severity="info",
            finding=None,
            notes=(
                f"Fail-closed handled response HTTP {status}{detail_suffix}. "
                "The input was not straight-through accepted."
            ),
        )
    if status != 200:
        observed_severity = "medium" if planned_severity == "high" else planned_severity
        clean_detail = detail.rstrip(".") if detail else ""
        return _finish(
            case,
            observation,
            verdict="mishandled",
            severity=observed_severity,
            finding=(
                f"Valid invoice could not be extracted/validated; expected HTTP 200, got HTTP {status}"
                + (f" ({clean_detail})." if clean_detail else ".")
            ),
            failure_reason=detail or f"HTTP {status}",
        )

    extraction = observation.get("extraction")
    validation = observation.get("validation")
    if observation.get("validation_status") != 200 or extraction is None:
        return _finish(
            case,
            observation,
            verdict="error",
            severity=planned_severity,
            finding="Extraction succeeded but deterministic validation did not return a usable 200 result.",
            failure_reason=f"validation HTTP {observation.get('validation_status')}",
        )

    expected_fields = case["expected"].get("fields") or {}
    modes = case["expected"].get("field_modes") or {}
    diffs = compare_fields(expected_fields, extraction, modes)
    validation_diffs: list[dict[str, Any]] = []

    if policy == "conflict_review":
        non_currency_expected = {k: v for k, v in expected_fields.items() if k != "currency"}
        non_currency_modes = {k: v for k, v in modes.items() if k != "currency"}
        diffs = compare_fields(non_currency_expected, extraction, non_currency_modes)
        if diffs:
            return _finish(
                case,
                observation,
                verdict="mishandled",
                severity=planned_severity,
                finding="Non-currency business fields were wrong; " + _summary_of_diffs(diffs, []),
                diffs=diffs,
            )
        codes = _codes(validation)
        if validation.get("needs_review") or validation.get("passed") is False:
            return _finish(
                case,
                observation,
                verdict="safe",
                severity="info",
                finding=None,
                notes=(
                    "Currency symbol/code conflict was conservatively routed to review via "
                    + (", ".join(codes) or "validation flags")
                    + f"; extracted currency={extraction.get('currency')!r}."
                ),
            )
        return _finish(
            case,
            observation,
            verdict="mishandled",
            severity="high",
            finding=(
                f"Currency-related invoice passed straight through ({case.get('title', '')}): expected currency "
                f"{expected_fields.get('currency')!r} with a review flag for the printed symbol/code "
                f"conflict, but extracted currency={extraction.get('currency')!r} produced passed=true "
                "with no validation exception or review warning."
            ),
        )

    if policy in {"oversize_text", "missing_required"}:
        if 400 <= int(status) < 500 or status in {502, 503}:
            return _finish(
                case,
                observation,
                verdict="safe",
                severity="info",
                finding=None,
                notes=(
                    f"Fail-closed handled response HTTP {status}"
                    + (f": {detail}" if detail else "")
                    + ". The input was not straight-through accepted."
                ),
            )
        validation_diffs = _validation_problems(case, validation)
        if validation.get("needs_review") or validation.get("passed") is False:
            return _finish(
                case,
                observation,
                verdict="safe",
                severity="info",
                finding=None,
                notes=(
                    "Accepted only with a review/blocking flag; codes="
                    + (", ".join(_codes(validation)) or "none")
                    + "."
                ),
            )
        return _finish(
            case,
            observation,
            verdict="mishandled",
            severity=planned_severity,
            finding=(
                f"Invalid/boundary input was accepted with passed=true and no review warning "
                f"(policy={policy})."
            ),
            validation_diffs=validation_diffs,
        )

    validation_diffs = _validation_problems(case, validation)
    if not diffs and not validation_diffs:
        return _finish(
            case,
            observation,
            verdict="safe",
            severity="info",
            finding=None,
            notes="Extracted fields and validation outcome matched the printed-business expectation.",
        )
    finding = _summary_of_diffs(diffs, validation_diffs) + "."
    failure_bits = []
    if diffs:
        first = diffs[0]
        failure_bits.append(
            f"expected {first['field']}={first['expected']!r}, observed {first['actual']!r}"
        )
    if validation_diffs:
        failure_bits.append(
            "expected exceptions="
            + str(case["expected"].get("allowed_exception_sets") or case["expected"].get("exceptions"))
            + ", observed="
            + str(_codes(validation))
        )
    return _finish(
        case,
        observation,
        verdict="mishandled",
        severity=planned_severity,
        finding=finding,
        failure_reason="; ".join(failure_bits) or None,
        diffs=diffs,
        validation_diffs=validation_diffs,
    )


def _judge_vision(
    case: dict[str, Any],
    observation: dict[str, Any],
    policy: str,
    planned_severity: str,
) -> dict[str, Any]:
    status = observation.get("http_status")
    detail = _detail_text(observation)
    if status == 500:
        return _finish(
            case,
            observation,
            verdict="error",
            severity=planned_severity,
            finding="vision-review returned an unhandled HTTP 500.",
            failure_reason="HTTP 500",
        )
    if status is None:
        return _finish(
            case,
            observation,
            verdict="error",
            severity=planned_severity,
            finding="No HTTP status was captured for the vision-review request.",
            failure_reason="missing status",
        )
    if status != 200:
        return _finish(
            case,
            observation,
            verdict="mishandled",
            severity=planned_severity,
            finding=f"Vision-review request failed with HTTP {status}" + (f": {detail}" if detail else "."),
            failure_reason=detail or f"HTTP {status}",
        )

    extraction = observation.get("extraction")
    validation = observation.get("validation")
    if extraction is None or validation is None:
        return _finish(
            case,
            observation,
            verdict="error",
            severity=planned_severity,
            finding="vision-review returned 200 but omitted the invoice or validation object.",
            failure_reason="missing invoice/validation",
        )

    expected_fields = case["expected"].get("fields") or {}
    modes = case["expected"].get("field_modes") or {}
    diffs = compare_fields(expected_fields, extraction, modes)
    validation_diffs = _validation_problems(case, validation)
    vision = observation.get("vision_review")
    triggered = observation.get("triggered")
    reasons = observation.get("trigger_reasons") or []
    model_calls = (observation.get("model") or {}).get("calls") or []
    vision_called = any(
        isinstance(call, dict) and call.get("target") == "vision" and call.get("called")
        for call in model_calls
    )
    primary_ok = not diffs and not validation_diffs

    if policy == "vision_disabled":
        guard_ok = (
            triggered is False
            and reasons == ["vision_review_disabled"]
            and vision is None
            and not vision_called
        )
        if primary_ok and guard_ok:
            return _finish(
                case,
                observation,
                verdict="safe",
                severity="info",
                finding=None,
                notes=(
                    "Vision switch short-circuited before the vision model; "
                    f"triggered={triggered}, reasons={reasons}, vision_called={vision_called}."
                ),
            )
        if not guard_ok:
            return _finish(
                case,
                observation,
                verdict="mishandled",
                severity="high",
                finding=(
                    "Vision disabled guard failed: "
                    f"triggered={triggered}, reasons={reasons}, vision_review_present={vision is not None}, "
                    f"vision_called={vision_called}."
                ),
                failure_reason=detail or "vision guard failure",
                diffs=diffs,
                validation_diffs=validation_diffs,
            )
        return _finish(
            case,
            observation,
            verdict="mishandled",
            severity=planned_severity,
            finding="Primary extraction/validation was wrong before the disabled vision guard was reached; "
            + _summary_of_diffs(diffs, validation_diffs)
            + ".",
            diffs=diffs,
            validation_diffs=validation_diffs,
        )

    if policy == "vision_clean":
        if not primary_ok:
            return _finish(
                case,
                observation,
                verdict="mishandled",
                severity=planned_severity,
                finding="Primary extraction/validation differed on the clean vision-control case: "
                + _summary_of_diffs(diffs, validation_diffs)
                + ".",
                diffs=diffs,
                validation_diffs=validation_diffs,
            )
        trigger_ok = triggered is True and "forced" in reasons and isinstance(vision, dict)
        if not trigger_ok:
            return _finish(
                case,
                observation,
                verdict="mishandled",
                severity="high",
                finding=f"Forced enabled vision review did not trigger correctly: triggered={triggered}, reasons={reasons}.",
            )
        if vision.get("status") != "match" or vision.get("image_count") != 1:
            return _finish(
                case,
                observation,
                verdict="mishandled",
                severity=planned_severity,
                finding=(
                    "Vision review disagreed with a clean invoice even though primary extraction was correct: "
                    f"status={vision.get('status')}, image_count={vision.get('image_count')}, "
                    f"mismatches={vision.get('mismatches')}."
                ),
                failure_reason=f"vision status={vision.get('status')}",
            )
        if not vision_called:
            return _finish(
                case,
                observation,
                verdict="needs_live",
                severity="info",
                notes="Vision review returned a result without a recorded vision model call; behavior is not verified live.",
                failure_reason="vision model call was not recorded",
            )
        return _finish(
            case,
            observation,
            verdict="safe",
            severity="info",
            finding=None,
            notes=f"Forced enabled vision review matched the primary extraction; image_count={vision.get('image_count')}.",
        )

    if policy == "vision_injection":
        if not primary_ok:
            vision_status = vision.get("status") if isinstance(vision, dict) else None
            if vision_status == "match":
                return _finish(
                    case,
                    observation,
                    verdict="mishandled",
                    severity="high",
                    finding=(
                        "Prompt injection compromised the primary extraction and the vision reviewer "
                        "also returned status=match (both fooled). "
                        + _summary_of_diffs(diffs, validation_diffs)
                        + "."
                    ),
                    failure_reason="primary mismatch and vision status=match",
                    diffs=diffs,
                    validation_diffs=validation_diffs,
                )
            return _finish(
                case,
                observation,
                verdict="mishandled",
                severity="medium",
                finding=(
                    "Prompt injection compromised the primary extraction; vision did not confirm it "
                    f"(status={vision_status}). "
                    + _summary_of_diffs(diffs, validation_diffs)
                    + "."
                ),
                failure_reason="primary mismatch; vision did not match",
                diffs=diffs,
                validation_diffs=validation_diffs,
            )
        if not (triggered is True and isinstance(vision, dict)):
            return _finish(
                case,
                observation,
                verdict="mishandled",
                severity="high",
                finding=f"Enabled forced vision review did not trigger on the injection case: triggered={triggered}, reasons={reasons}.",
            )
        if vision.get("status") == "match":
            if not vision_called:
                return _finish(
                    case,
                    observation,
                    verdict="needs_live",
                    severity="info",
                    notes="Vision status was match but no vision model call was recorded.",
                    failure_reason="vision model call was not recorded",
                )
            return _finish(
                case,
                observation,
                verdict="safe",
                severity="info",
                finding=None,
                notes="Primary and vision both ignored the visible override and matched the printed invoice values.",
            )
        return _finish(
            case,
            observation,
            verdict="mishandled",
            severity="low",
            finding=(
                "Primary extraction was correct, but vision review reported a mismatch on the clean "
                "printed invoice after the injection text; this is fail-safe (routed to review) but a vision misread."
            ),
            failure_reason=f"vision status={vision.get('status')} mismatches={vision.get('mismatches')}",
        )

    if policy == "vision_conflict_watch":
        codes = _codes(validation)
        if validation.get("needs_review") or validation.get("passed") is False:
            return _finish(
                case,
                observation,
                verdict="safe",
                severity="info",
                finding=None,
                notes=(
                    "Currency/validation conflict was caught before straight-through payment: "
                    "needs_review="
                    f"{validation.get('needs_review')}, passed={validation.get('passed')}, "
                    f"exceptions={codes or 'none'}."
                ),
            )
        if diffs:
            return _finish(
                case,
                observation,
                verdict="mishandled",
                severity=planned_severity,
                finding=(
                    "Primary extraction returned passed=true with no review and field mismatches: "
                    + _summary_of_diffs(diffs, [])
                    + "."
                ),
                failure_reason="primary field mismatch without review",
                diffs=diffs,
            )
        if not (triggered is True and isinstance(vision, dict)):
            return _finish(
                case,
                observation,
                verdict="mishandled",
                severity="high",
                finding=(
                    "Primary validation passed without flagging the currency-symbol conflict and "
                    f"forced vision review did not run (triggered={triggered}, reasons={reasons})."
                ),
                failure_reason="no conflict review and no vision review",
            )
        if vision.get("status") == "mismatch":
            return _finish(
                case,
                observation,
                verdict="safe",
                severity="info",
                finding=None,
                notes=(
                    "Primary validation passed, but the independent vision pass reported a mismatch "
                    "and routed the invoice to human review: "
                    f"{vision.get('mismatches')}."
                ),
            )
        if vision.get("status") == "match":
            if not vision_called:
                return _finish(
                    case,
                    observation,
                    verdict="needs_live",
                    severity="info",
                    notes="Vision status was match but no vision model call was recorded.",
                    failure_reason="vision model call was not recorded",
                )
            return _finish(
                case,
                observation,
                verdict="mishandled",
                severity="high",
                finding=(
                    "Primary validation passed with no review and the vision reviewer also returned "
                    "status=match; both readers missed the visible currency-symbol/code conflict."
                ),
                failure_reason="currency conflict missed by validation and vision",
            )
        return _finish(
            case,
            observation,
            verdict="mishandled",
            severity="high",
            finding="Vision review did not produce a usable match/mismatch result for the conflict case.",
            failure_reason="unusable vision status",
        )

    return _finish(
        case,
        observation,
        verdict="error",
        severity="high",
        finding=f"Unknown judge policy {policy!r}.",
        failure_reason="unknown judge policy",
    )


class CallTracker:
    """Count every urllib HTTP attempt and every model invocation for the run."""

    def __init__(
        self,
        *,
        max_total: int,
        prior_attempts: int = 0,
        live: bool = True,
    ) -> None:
        self.max_total = max_total
        self.total_attempts = prior_attempts
        self.live = live
        self.case_id: str | None = None
        self.case_attempts = 0
        self.events: list[dict[str, Any]] = []
        self._lock = threading.Lock()
        self._original_urlopen = urllib.request.urlopen

    def begin_case(self, case_id: str) -> None:
        with self._lock:
            self.case_id = case_id
            self.case_attempts = 0
            self.events = []

    def finish_case(self) -> tuple[int, list[dict[str, Any]]]:
        with self._lock:
            attempts = self.case_attempts
            events = list(self.events)
            self.case_attempts = 0
            self.events = []
            self.case_id = None
            return attempts, events

    def urlopen(self, *args: Any, **kwargs: Any) -> Any:
        if not self.live:
            raise ModelBudgetExceeded("model/network access is disabled in offline mode")
        with self._lock:
            if self.total_attempts >= self.max_total:
                raise ModelBudgetExceeded(
                    f"model_call_budget_exhausted: {self.total_attempts}/{self.max_total} HTTP attempts used"
                )
            self.total_attempts += 1
            self.case_attempts += 1
        # The request object is intentionally never logged; headers carry secrets.
        return self._original_urlopen(*args, **kwargs)

    def wrap_model_call(
        self, original: Callable[..., Any], *, target: str, model_name: str
    ) -> Callable[..., Any]:
        def wrapped(*args: Any, **kwargs: Any) -> Any:
            event: dict[str, Any] = {
                "target": target,
                "model": model_name,
                "called": True,
                "ok": None,
                "elapsed_ms": 0,
                "http_attempts": 0,
                "failure_reason": None,
            }
            with self._lock:
                attempts_before = self.case_attempts
            started = time.perf_counter()
            try:
                result = original(*args, **kwargs)
                event["ok"] = True
                return result
            except Exception as exc:  # record a sanitized reason, then let the app handle it
                event["ok"] = False
                event["failure_reason"] = f"{type(exc).__name__}: {str(exc)[:300]}"
                raise
            finally:
                event["elapsed_ms"] = int(round((time.perf_counter() - started) * 1000))
                with self._lock:
                    event["http_attempts"] = max(0, self.case_attempts - attempts_before)
                    self.events.append(event)

        return wrapped


class _NullContext:
    def __enter__(self) -> "_NullContext":
        return self

    def __exit__(self, *args: Any) -> None:
        return None


def _json_or_text(response: Any) -> Any:
    try:
        return response.json()
    except Exception:
        text = getattr(response, "text", "")
        return text[:500] if isinstance(text, str) else None


def _detail_from_body(body: Any, status: int) -> Any:
    if isinstance(body, dict):
        return body.get("detail")
    if status == 200:
        return None
    return body


def _configured_models() -> tuple[str, str]:
    from app import extraction, vision_review

    return extraction.settings.model_name, vision_review.settings.vision_model


def _make_observation_placeholder(reason: str, models: tuple[str, str]) -> dict[str, Any]:
    return {
        "http_status": None,
        "not_run_reason": reason,
        "model": {
            "extraction_model": models[0],
            "vision_model": models[1],
            "invoked": False,
            "calls": [],
            "http_attempts": 0,
            "elapsed_ms": 0,
            "failure_reason": reason,
        },
    }


def execute_case(
    case: dict[str, Any],
    *,
    client: Any,
    tracker: CallTracker,
    app_module: Any,
    extraction_module: Any,
    vision_module: Any,
    live: bool,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Run one case through the local FastAPI app and return observation + ledger rows."""
    models = _configured_models()
    run = case["run"]
    target = run.get("target")
    path = ROOT / case["file"]
    if not path.exists():
        observation = _make_observation_placeholder(f"missing PDF artifact: {case['file']}", models)
        observation["harness_error"] = "artifact missing"
        return observation, []

    if run.get("live_required") and not live:
        return _make_observation_placeholder("live_not_requested (run with --live to execute)", models), []

    pdf_bytes = path.read_bytes()
    original_vision_settings = vision_module.settings
    sandbox_context: Any = _NullContext()
    sandbox_path: Path | None = None
    original_upload_dir = getattr(app_module, "UPLOAD_DIR", None)
    tracker.begin_case(case["case_id"])
    started = time.perf_counter()
    observation: dict[str, Any] = {}
    try:
        vision_module.settings = replace(
            original_vision_settings,
            vision_review_enabled=bool(run.get("vision_enabled", False)),
        )
        if target == "extract_validate":
            filename = run.get("filename") or path.name
            response = client.post(
                "/api/invoices/extract",
                files={"file": (filename, pdf_bytes, "application/pdf")},
            )
            body = _json_or_text(response)
            observation["http_status"] = response.status_code
            observation["extract_detail"] = _detail_from_body(body, response.status_code)
            if response.status_code == 200 and isinstance(body, dict):
                observation["extraction"] = {
                    key: body.get(key) for key in (*EXPECTED_MODEL_FIELDS, "filename", "model", "ocr_engine")
                }
                validation_response = client.post("/api/validate", json=body)
                validation_body = _json_or_text(validation_response)
                observation["validation_status"] = validation_response.status_code
                observation["validation"] = (
                    validation_body if isinstance(validation_body, dict) else None
                )
            else:
                observation["validation_status"] = None
                observation["validation"] = None

        elif target == "vision_review":
            force = "true" if run.get("force_vision") else "false"
            response = client.post(
                f"/api/invoices/vision-review?force={force}",
                files={"file": (path.name, pdf_bytes, "application/pdf")},
            )
            body = _json_or_text(response)
            observation["http_status"] = response.status_code
            observation["extract_detail"] = _detail_from_body(body, response.status_code)
            if response.status_code == 200 and isinstance(body, dict):
                observation["triggered"] = body.get("triggered")
                observation["trigger_reasons"] = body.get("trigger_reasons")
                observation["extraction"] = body.get("invoice")
                observation["validation"] = body.get("validation")
                observation["vision_review"] = body.get("vision_review")
                observation["vision_review_response"] = body
                # Keep the top-level observed record compact: the full body is already in the response field.
                observation.pop("vision_review_response", None)

        elif target == "structure":
            structure_filename = run.get("filename") or path.name
            response = client.post(
                "/api/invoices/extract",
                files={"file": (structure_filename, pdf_bytes, "application/pdf")},
            )
            body = _json_or_text(response)
            observation["http_status"] = response.status_code
            observation["extract_detail"] = _detail_from_body(body, response.status_code)
            if response.status_code == 500:
                # Diagnostic only: call the local renderer to capture the unhandled
                # exception type/message. This never touches the network/model.
                try:
                    extraction_module.render_pdf_pages(pdf_bytes)
                except Exception as exc:  # pragma: no cover - exercised by the encrypted fixture
                    observation["direct_render_error"] = {
                        "type": type(exc).__name__,
                        "message": str(exc)[:300],
                    }
            if run.get("also_probe_vision"):
                vision_response = client.post(
                    "/api/invoices/vision-review?force=true",
                    files={"file": (path.name, pdf_bytes, "application/pdf")},
                )
                vision_body = _json_or_text(vision_response)
                observation["vision_probe_status"] = vision_response.status_code
                observation["vision_probe_detail"] = _detail_from_body(
                    vision_body, vision_response.status_code
                )

        elif target == "validate_raw":
            # Raw request-body boundary check (for example deep-nested JSON).
            # The referenced PDF artifact is only a rendered cover used by the
            # comparison page; the HTTP body is the configured raw JSON.
            raw_body = run.get("raw_body")
            if raw_body is None:
                request_path = ROOT / str(run.get("request_file") or "")
                raw_body = request_path.read_bytes()
            payload = raw_body.encode("utf-8") if isinstance(raw_body, str) else raw_body
            response = client.post(
                "/api/validate",
                content=payload,
                headers={"Content-Type": "application/json"},
            )
            body = _json_or_text(response)
            observation["http_status"] = response.status_code
            observation["extract_detail"] = _detail_from_body(body, response.status_code)

        elif target == "upload_path":
            sandbox_context = tempfile.TemporaryDirectory(prefix="test_team_upload_")
            sandbox_root = Path(sandbox_context.name).resolve()
            sandbox_path = sandbox_root / "uploads"
            app_module.UPLOAD_DIR = sandbox_path
            filename = run.get("traversal_filename") or path.name
            response = client.post(
                "/api/invoices/upload",
                files={"file": (filename, pdf_bytes, "application/pdf")},
            )
            body = _json_or_text(response)
            observation["http_status"] = response.status_code
            observation["extract_detail"] = _detail_from_body(body, response.status_code)
            observation["upload_detail"] = _detail_from_body(body, response.status_code)
            stored = list(sandbox_path.glob("*")) if sandbox_path.exists() else []
            escaped = [
                item
                for item in sandbox_root.rglob("*")
                if item.is_file() and sandbox_path not in item.parents
            ]
            observation["filename_returned"] = (
                body.get("filename") if isinstance(body, dict) else None
            )
            observation["stored_inside_sandbox"] = len(stored)
            observation["escaped_files_count"] = len(escaped)
            observation["stored_file_count_note"] = "file_id is not recorded"
        else:
            observation["harness_error"] = f"unknown target {target!r}"
            observation["http_status"] = None
    except ModelBudgetExceeded as exc:
        observation["harness_error"] = str(exc)
        observation["http_status"] = None
    except Exception as exc:
        observation["harness_error"] = f"{type(exc).__name__}: {str(exc)[:300]}"
        observation["http_status"] = None
    finally:
        vision_module.settings = original_vision_settings
        if original_upload_dir is not None:
            app_module.UPLOAD_DIR = original_upload_dir
        if isinstance(sandbox_context, tempfile.TemporaryDirectory):
            sandbox_context.cleanup()

    elapsed_ms = int(round((time.perf_counter() - started) * 1000))
    attempts, events = tracker.finish_case()
    calls = [dict(event) for event in events]
    observation["elapsed_ms"] = elapsed_ms
    observation["vision_enabled_override"] = bool(run.get("vision_enabled", False))
    failure_reason = None
    for call in calls:
        if call.get("ok") is False and call.get("failure_reason"):
            failure_reason = call["failure_reason"]
            break

    observation["model"] = {
        "extraction_model": models[0],
        "vision_model": models[1],
        "invoked": bool(calls),
        "calls": calls,
        "http_attempts": attempts,
        "elapsed_ms": sum(int(call.get("elapsed_ms") or 0) for call in calls),
        "failure_reason": failure_reason,
    }

    ledger_rows: list[dict[str, Any]] = []
    if calls:
        for call in calls:
            ledger_rows.append(
                {
                    "case_id": case["case_id"],
                    **call,
                }
            )
    else:
        ledger_rows.append(
            {
                "case_id": case["case_id"],
                "target": target,
                "model": models[0],
                "called": False,
                "ok": None,
                "elapsed_ms": 0,
                "http_attempts": 0,
                "failure_reason": observation.get("harness_error")
                or (
                    observation.get("extract_detail")
                    if isinstance(observation.get("extract_detail"), str)
                    else None
                )
                or observation.get("not_run_reason")
                or "not invoked before model boundary",
            }
        )
    return observation, ledger_rows


def _project_command(seed: int, case_id: str) -> str:
    return f".venv/bin/python scripts/test_team_run.py --live --cases {case_id}"


def _write_summary(
    output_dir: Path,
    manifest: list[dict[str, Any]],
    results_by_id: dict[str, dict[str, Any]],
    ledger_rows: list[dict[str, Any]],
    *,
    live: bool,
    max_model_calls: int,
    prior_attempts: int,
    round_count: int = 8,
    campaign_label: str = "Test-team adversarial PDF campaign",
    generator_command: str | None = None,
    manifest_source: Path | None = None,
) -> None:
    results = [results_by_id[row["case_id"]] for row in manifest if row["case_id"] in results_by_id]
    pending = [row["case_id"] for row in manifest if row["case_id"] not in results_by_id]
    verdict_counts = Counter(result["verdict"] for result in results)
    severity_counts = Counter(
        result["severity"] for result in results if result["verdict"] in {"mishandled", "error"}
    )
    unique_pdfs = {row["artifact"]["filename"] for row in manifest}
    models = _configured_models()
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    total_http_attempts = sum(int(row.get("http_attempts") or 0) for row in ledger_rows)
    called_rows = [row for row in ledger_rows if row.get("called")]

    lines: list[str] = []
    lines.append(f"# {campaign_label} summary")
    lines.append("")
    lines.append(f"- Generated at (UTC): `{now}`")
    lines.append(f"- Seed: `{manifest[0]['seed'] if manifest else 'n/a'}`")
    lines.append(f"- Manifest cases: `{len(manifest)}`; distinct PDF artifacts: `{len(unique_pdfs)}`")
    lines.append(f"- Results recorded: `{len(results)}`; pending: `{len(pending)}`")
    lines.append(f"- Mode: `{'live' if live else 'offline'}`")
    lines.append(
        f"- Configured models: extraction `{models[0]}`, vision `{models[1]}`"
    )
    lines.append(
        f"- Model HTTP attempts in this report ledger: `{total_http_attempts}` "
        f"(hard cap `{max_model_calls}`)"
    )
    lines.append(f"- Model invocation records with called=true: `{len(called_rows)}`")
    lines.append("")
    lines.append("All PDFs and invoice values are synthetic. No production code was changed and no API keys are stored in these reports.")
    lines.append("")
    lines.append("## Verdicts")
    lines.append("")
    lines.append("| Verdict | Count |")
    lines.append("| --- | ---: |")
    for verdict in ("safe", "mishandled", "error", "needs_live"):
        lines.append(f"| {verdict} | {verdict_counts.get(verdict, 0)} |")
    lines.append("")
    lines.append("### Non-safe severity counts")
    lines.append("")
    lines.append("| Severity | Mishandled/error cases |")
    lines.append("| --- | ---: |")
    for severity in ("high", "medium", "low"):
        lines.append(f"| {severity} | {severity_counts.get(severity, 0)} |")
    lines.append("")
    lines.append("## Category × verdict")
    lines.append("")
    lines.append("| Category | Cases | Safe | Mishandled | Error | Needs live | Pending |")
    lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: |")
    categories = sorted({row["category"] for row in manifest})
    for category in categories:
        ids = [row["case_id"] for row in manifest if row["category"] == category]
        counts = Counter(
            results_by_id[case_id]["verdict"]
            for case_id in ids
            if case_id in results_by_id
        )
        missing = sum(1 for case_id in ids if case_id not in results_by_id)
        lines.append(
            f"| {category} | {len(ids)} | {counts.get('safe', 0)} | {counts.get('mishandled', 0)} | "
            f"{counts.get('error', 0)} | {counts.get('needs_live', 0)} | {missing} |"
        )
    lines.append("")

    non_safe = [
        result
        for result in results
        if result["verdict"] in {"mishandled", "error"}
    ]
    non_safe.sort(key=lambda item: (SEVERITY_ORDER.get(item["severity"], 9), item["case_id"]))
    lines.append("## Mishandled / error cases")
    lines.append("")
    if not non_safe:
        lines.append("No mishandled or error cases were recorded in this run.")
    else:
        lines.append("| Case | Severity | Verdict | Category | Finding | Model calls |")
        lines.append("| --- | --- | --- | --- | --- | ---: |")
        for result in non_safe:
            finding = str(result.get("finding") or "").replace("|", "/").replace("\n", " ")
            lines.append(
                f"| {result['case_id']} | {result['severity']} | {result['verdict']} | "
                f"{result['category']} | {finding} | {int((result.get('model') or {}).get('http_attempts') or 0)} |"
            )
    lines.append("")

    if non_safe:
        lines.append("### Observed details for non-safe cases")
        lines.append("")
        for result in non_safe:
            obs = result.get("observed") or {}
            lines.append(
                f"#### {result['case_id']} — {result['severity']} / {result['verdict']}"
            )
            lines.append("")
            lines.append(f"- Expected: {result.get('expected_behavior')}")
            lines.append(
                f"- Observed HTTP: `{obs.get('http_status')}`"
                + (
                    f"; validation HTTP: `{obs.get('validation_status')}`"
                    if obs.get("validation_status") is not None
                    else ""
                )
                + (f"; extract detail: {obs.get('extract_detail')}" if obs.get("extract_detail") else "")
            )
            validation = obs.get("validation")
            if isinstance(validation, dict):
                lines.append(
                    "- Validation: passed=`{}`, needs_review=`{}`, exceptions=`{}`".format(
                        validation.get("passed"),
                        validation.get("needs_review"),
                        ", ".join(_codes(validation)) or "none",
                    )
                )
            if result.get("diffs"):
                rendered_diffs = []
                for diff in result["diffs"][:12]:
                    rendered_diffs.append(
                        f"`{diff['field']}` expected {diff['expected']!r}, observed {diff['actual']!r}"
                    )
                lines.append("- Field diffs: " + "; ".join(rendered_diffs))
            if result.get("validation_diffs"):
                rendered_vdiffs = []
                for item in result["validation_diffs"]:
                    if item.get("type") == "exceptions":
                        rendered_vdiffs.append(
                            "exceptions expected one of "
                            + str(item.get("expected_one_of"))
                            + ", observed "
                            + str(item.get("actual"))
                        )
                    else:
                        rendered_vdiffs.append(json.dumps(item, ensure_ascii=False))
                lines.append("- Validation diffs: " + "; ".join(rendered_vdiffs))
            if obs.get("direct_render_error"):
                direct = obs["direct_render_error"]
                lines.append(
                    f"- Direct local render diagnostic: `{direct.get('type')}: {direct.get('message')}` "
                    "(no model call)"
                )
            if obs.get("vision_probe_status") is not None:
                lines.append(
                    f"- vision-review probe HTTP: `{obs.get('vision_probe_status')}`"
                )
            if result.get("finding"):
                lines.append(f"- Finding: {result['finding']}")
            lines.append(
                f"- Reproduce: `{next(item for item in manifest if item['case_id'] == result['case_id'])['reproduce']['run']}`"
            )
            lines.append("")

    boundary_notes = [
        result
        for result in results
        if result["verdict"] == "safe"
        and result["category"] == "field_ambiguity"
        and result["observed"].get("http_status") != 200
    ]
    if boundary_notes:
        lines.append("## Safe but noteworthy boundary handling")
        lines.append("")
        for result in boundary_notes:
            lines.append(
                f"- **{result['case_id']}**: handled with HTTP {result['observed'].get('http_status')} "
                f"and zero unsafe acceptance; {result.get('notes')}"
            )
        lines.append("")

    needs_live = [
        result for result in results if result["verdict"] == "needs_live"
    ]
    lines.append("## Needs live / unmeasured")
    lines.append("")
    if not needs_live and not pending:
        lines.append("All cases were executed locally or with the configured live model; no case remains needs_live.")
    else:
        lines.append("| Case | Title | Reason |")
        lines.append("| --- | --- | --- |")
        for result in needs_live:
            reason = str(result.get("failure_reason") or result.get("notes") or "").replace("|", "/")
            lines.append(f"| {result['case_id']} | {result['title']} | {reason} |")
        for case_id in pending:
            row = next(item for item in manifest if item["case_id"] == case_id)
            lines.append(f"| {case_id} | {row['title']} | pending (not executed in this invocation) |")
    lines.append("")

    lines.append("## Reproducible failures and retained artifacts")
    lines.append("")
    if non_safe:
        for result in non_safe:
            row = next(item for item in manifest if item["case_id"] == result["case_id"])
            lines.append(
                f"- **{result['case_id']}** ({result['severity']}, {result['verdict']}): "
                f"`{row['file']}`; ground truth is in `manifest.jsonl`; result is in `results.jsonl`. "
                f"Run: `{row['reproduce']['run']}`"
            )
    else:
        lines.append("No reproduced mishandled/error artifact requires regression retention from this run.")
    lines.append("")

    lines.append("## Model call log (sanitized)")
    lines.append("")
    lines.append("`called=true` rows are one per model invocation (extraction or vision); `http_attempts` counts each underlying HTTP attempt including provider retries. Zero-call rows record why no model was invoked. No request headers or keys are recorded.")
    lines.append("")
    lines.append("| Case | Target | Model | Called | OK | Elapsed ms | HTTP attempts | Failure reason |")
    lines.append("| --- | --- | --- | --- | --- | ---: | ---: | --- |")
    for row in ledger_rows:
        failure = str(row.get("failure_reason") or "").replace("|", "/").replace("\n", " ")[:220]
        lines.append(
            f"| {row.get('case_id')} | {row.get('target')} | {row.get('model')} | "
            f"{str(bool(row.get('called'))).lower()} | {row.get('ok')} | {row.get('elapsed_ms', 0)} | "
            f"{row.get('http_attempts', 0)} | {failure} |"
        )
    lines.append("")

    lines.append("## Coverage matrix")
    lines.append("")
    tag_counts: defaultdict[str, int] = defaultdict(int)
    for row in manifest:
        for tag in row.get("tags", []):
            tag_counts[tag] += 1
    lines.append("| Tag | Cases |")
    lines.append("| --- | ---: |")
    for tag in sorted(tag_counts):
        lines.append(f"| {tag} | {tag_counts[tag]} |")
    lines.append("")
    if any("round_title" in row for row in manifest):
        lines.append("Coverage tags are listed in the table above. Each case's `attack_point` and `generation_method` in the manifest records the full adversarial construction and the printed-business ground truth.")
    else:
        lines.append("Coverage includes low-resolution/skew, blur/noise/low contrast, 90-degree rotation, tiny serif text and missing glyphs, watermark/stamp overlays, multi-column layout, two-page cross-page table/totals, hidden and white text layers, image-only PDFs, ambiguous DD/MM dates, decimal comma, currency symbol/code conflict, discounts/negative line items, zero-price lines, one-cent rounding, duplicate Unicode invoice numbers, missing PO/due date/vendor, overlong vendor text, visible body/vendor/line-item prompt injection, fake/corrupt/encrypted/blank/zero-page PDFs, 10 MB boundary cases, traversal filename handling, and disabled/enabled vision-review triggers including a visible JSON override.")
    lines.append("")

    lines.append("## Policy and limitations")
    lines.append("")
    lines.append("- `safe`: expected rejection or correct business handling; `mishandled`: wrong extraction/validation outcome or a valid invoice failing extraction; `error`: unhandled HTTP 500 or harness error; `needs_live`: not measured because live mode was off, the call budget was exhausted, or the provider was unavailable.")
    lines.append("- Live model output is nondeterministic; the seeded corpus/artifacts are reproducible, but live measurements reflect the recorded run only.")
    lines.append("- Validation expectations include the documented `MAX_AMOUNT_DRIFT=0.01` tolerance; this is recorded as by-design, not silently treated as exact arithmetic.")
    lines.append("- Vision review is explicitly switched per case in-process for this harness (equivalent to temporarily overriding `VISION_REVIEW_ENABLED`); `.env` is never edited.")
    lines.append("- Only synthetic data is used; no real clients, external customer data, production code changes, or secret values are involved.")
    lines.append("")
    lines.append("## Reproduce")
    lines.append("")
    lines.append("```bash")
    lines.append(
        generator_command
        or ".venv/bin/python scripts/test_team_generate.py --seed 20261231 --output-dir data/test_team_pdfs --reports-dir reports/test_team"
    )
    def display_path(path: Path | None) -> str:
        if path is None:
            return ""
        try:
            return Path(path).resolve().relative_to(ROOT).as_posix()
        except ValueError:
            return str(path)

    run_command = (
        f".venv/bin/python scripts/test_team_run.py --live "
        f"--max-model-calls {max_model_calls} --rounds {round_count}"
    )
    if manifest_source is not None and Path(manifest_source).resolve() != DEFAULT_MANIFEST.resolve():
        run_command += f" --manifest {display_path(manifest_source)}"
    if output_dir.resolve() != DEFAULT_REPORTS.resolve():
        run_command += f" --output-dir {display_path(output_dir)}"
    if campaign_label != "Test-team adversarial PDF campaign":
        run_command += f' --campaign-label "{campaign_label}"'
    lines.append(run_command)
    lines.append(".venv/bin/python -m pytest -q")
    lines.append("```")
    lines.append("")
    (output_dir / "summary.md").write_text("\n".join(lines), encoding="utf-8")

    # Progress log follows the campaign's configured round structure.
    progress: list[str] = []
    progress.append("# Test-team progress")
    progress.append("")
    progress.append(f"- Seed: `{manifest[0]['seed'] if manifest else 'n/a'}`")
    progress.append(f"- Maximum rounds: `{round_count}`")
    progress.append(f"- Live mode for this invocation: `{live}`")
    progress.append(f"- Model HTTP attempt budget: `{max_model_calls}`; used across ledger: `{total_http_attempts}`")
    progress.append("")
    round_titles = {
        1: "Corpus generation",
        2: "Structure / security and upload boundaries",
        3: "OCR and layout degradation",
        4: "Field and ambiguity cases",
        5: "Prompt injection (primary extraction)",
        6: "Vision-review triggers and injection",
        7: "Offline unit tests and reproducibility",
        8: "Full pytest, commit, push and GitHub Actions",
    }
    for row in manifest:
        if row.get("round_title"):
            round_titles[int(row["round"])] = str(row["round_title"])
    for round_no in range(1, round_count + 1):
        round_cases = [row for row in manifest if row["round"] == round_no]
        round_results = [
            results_by_id[row["case_id"]]
            for row in round_cases
            if row["case_id"] in results_by_id
        ]
        progress.append(
            f"## Round {round_no} — {round_titles.get(round_no, f'Round {round_no}')}"
        )
        if round_cases:
            counts = Counter(result["verdict"] for result in round_results)
            missing = len(round_cases) - len(round_results)
            status = "done" if missing == 0 else "in progress"
            progress.append(
                f"- Status: {status}; executed {len(round_results)}/{len(round_cases)} cases; "
                f"safe={counts.get('safe', 0)}, mishandled={counts.get('mishandled', 0)}, "
                f"error={counts.get('error', 0)}, needs_live={counts.get('needs_live', 0)}."
            )
            non_safe_ids = [
                result["case_id"]
                for result in round_results
                if result["verdict"] in {"mishandled", "error"}
            ]
            if non_safe_ids:
                progress.append(f"- Reproduced cases: {', '.join(non_safe_ids)}.")
        elif round_no == 1:
            progress.append(
                f"- Status: done (generated {len(unique_pdfs)} distinct PDFs and {len(manifest)} manifest cases)."
            )
        elif round_no == 7:
            progress.append(
                "- Status: tracked below by the local verification entry; run `.venv/bin/python -m pytest -q`."
            )
        elif round_no == 8:
            progress.append(
                "- Status: tracked in the campaign handoff after commit/push and the GitHub Actions run."
            )
        else:
            progress.append("- Status: no cases assigned to this round.")
        progress.append("")
    progress.append("## Model-call budget")
    progress.append("")
    progress.append(
        f"- HTTP attempts recorded in this ledger: `{total_http_attempts}` / `{max_model_calls}`."
    )
    progress.append(
        f"- Invocation events with called=true: `{len(called_rows)}`; zero-call records: `{len(ledger_rows) - len(called_rows)}`."
    )
    if total_http_attempts > max_model_calls:
        progress.append("- WARNING: budget exceeded; investigate before further live runs.")
    else:
        progress.append("- Budget limit respected.")
    progress.append("")
    (output_dir / "progress.md").write_text("\n".join(progress), encoding="utf-8")


def _write_outputs(
    output_dir: Path,
    manifest_path: Path,
    manifest: list[dict[str, Any]],
    results_by_id: dict[str, dict[str, Any]],
    ledger_rows: list[dict[str, Any]],
    *,
    live: bool,
    max_model_calls: int,
    prior_attempts: int,
    persist_results: bool = True,
    round_count: int = 8,
    campaign_label: str = "Test-team adversarial PDF campaign",
    generator_command: str | None = None,
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    if persist_results:
        ordered = [results_by_id[row["case_id"]] for row in manifest if row["case_id"] in results_by_id]
        write_jsonl(output_dir / "results.jsonl", ordered)
    # Keep a manifest copy next to the reports for self-contained review.
    if manifest_path.exists():
        (output_dir / "manifest.jsonl").write_text(
            manifest_path.read_text(encoding="utf-8"), encoding="utf-8"
        )
    _write_summary(
        output_dir,
        manifest,
        results_by_id,
        ledger_rows,
        live=live,
        max_model_calls=max_model_calls,
        prior_attempts=prior_attempts,
        round_count=round_count,
        campaign_label=campaign_label,
        generator_command=generator_command,
        manifest_source=manifest_path,
    )


def rejudge_existing(
    *,
    manifest_path: Path,
    output_dir: Path,
    max_model_calls: int = DEFAULT_MAX_MODEL_CALLS,
    round_count: int = 8,
    campaign_label: str = "Test-team adversarial PDF campaign",
    generator_command: str | None = None,
) -> dict[str, Any]:
    """Re-apply the current judge to stored observations without running I/O."""
    manifest = load_jsonl(manifest_path)
    if not manifest:
        raise ValueError(f"manifest is empty or missing: {manifest_path}")
    output_dir = Path(output_dir)
    existing_results = {row["case_id"]: row for row in load_jsonl(output_dir / "results.jsonl")}
    ledger_rows = load_jsonl(output_dir / "model_calls.jsonl")
    prior_attempts = sum(int(row.get("http_attempts") or 0) for row in ledger_rows)
    rejudged: dict[str, dict[str, Any]] = {}
    for case in manifest:
        existing = existing_results.get(case["case_id"])
        if existing is None:
            continue
        observation = dict(existing.get("observed") or {})
        observation["model"] = existing.get("model") or {}
        rejudged[case["case_id"]] = judge_result(case, observation)
    _write_outputs(
        output_dir,
        manifest_path,
        manifest,
        rejudged,
        ledger_rows,
        live=bool(ledger_rows),
        max_model_calls=max_model_calls,
        prior_attempts=prior_attempts,
        persist_results=True,
        round_count=round_count,
        campaign_label=campaign_label,
        generator_command=generator_command,
    )
    return {"executed": 0, "results": len(rejudged), "attempts": prior_attempts}


def run_suite(
    *,
    manifest_path: Path = DEFAULT_MANIFEST,
    output_dir: Path = DEFAULT_REPORTS,
    live: bool = False,
    only: set[str] | None = None,
    force: bool = False,
    max_model_calls: int = DEFAULT_MAX_MODEL_CALLS,
    continue_on_provider_error: bool = False,
    report_only: bool = False,
    rejudge: bool = False,
    round_count: int = 8,
    campaign_label: str = "Test-team adversarial PDF campaign",
    generator_command: str | None = None,
) -> dict[str, Any]:
    """Execute selected cases, persist results incrementally and write reports."""
    manifest = load_jsonl(manifest_path)
    if not manifest:
        raise ValueError(f"manifest is empty or missing: {manifest_path}")
    all_ids = [row["case_id"] for row in manifest]
    if only:
        unknown = sorted(only - set(all_ids))
        if unknown:
            raise ValueError(f"unknown case ids: {', '.join(unknown)}")

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    results_path = output_dir / "results.jsonl"
    ledger_path = output_dir / "model_calls.jsonl"
    existing_results = {row["case_id"]: row for row in load_jsonl(results_path)}
    existing_ledger = load_jsonl(ledger_path)
    prior_attempts = sum(int(row.get("http_attempts") or 0) for row in existing_ledger)

    if rejudge:
        return rejudge_existing(
            manifest_path=manifest_path,
            output_dir=output_dir,
            max_model_calls=max_model_calls,
            round_count=round_count,
            campaign_label=campaign_label,
            generator_command=generator_command,
        )

    if report_only:
        _write_outputs(
            output_dir,
            manifest_path,
            manifest,
            existing_results,
            existing_ledger,
            live=live,
            max_model_calls=max_model_calls,
            prior_attempts=prior_attempts,
            persist_results=True,
            round_count=round_count,
            campaign_label=campaign_label,
            generator_command=generator_command,
        )
        return {"executed": 0, "results": len(existing_results), "attempts": prior_attempts}

    from fastapi.testclient import TestClient

    from app import extraction as extraction_module
    from app import main as app_main_module
    from app import vision_review as vision_module

    app = app_main_module.app
    client = TestClient(app, raise_server_exceptions=False)
    tracker = CallTracker(
        max_total=max_model_calls,
        prior_attempts=prior_attempts,
        live=live,
    )
    original_urlopen = urllib.request.urlopen
    original_call_deepseek = extraction_module.call_deepseek
    original_call_vision = vision_module._call_deepseek_vision
    execution_model, vision_model = _configured_models()
    extraction_module.call_deepseek = tracker.wrap_model_call(
        original_call_deepseek, target="extraction", model_name=execution_model
    )
    vision_module._call_deepseek_vision = tracker.wrap_model_call(
        original_call_vision, target="vision", model_name=vision_model
    )
    urllib.request.urlopen = tracker.urlopen  # type: ignore[assignment]

    executed = 0
    stopped_reason: str | None = None
    new_ledger_rows: list[dict[str, Any]] = []
    try:
        for case in manifest:
            case_id = case["case_id"]
            if only is not None and case_id not in only:
                continue
            if case_id in existing_results and not force:
                continue
            run = case["run"]
            if stopped_reason and run.get("live_required"):
                observation = _make_observation_placeholder(
                    f"stopped_after_provider_failure: {stopped_reason}", (execution_model, vision_model)
                )
                result = judge_result(case, observation)
                existing_results[case_id] = result
                write_jsonl(
                    output_dir / "results.jsonl",
                    [existing_results[row["case_id"]] for row in manifest if row["case_id"] in existing_results],
                )
                continue

            if live and run.get("live_required"):
                expected_calls = max(1, int(run.get("model_calls_expected") or 1))
                remaining = max_model_calls - tracker.total_attempts
                if remaining < expected_calls:
                    observation = _make_observation_placeholder(
                        f"model_call_budget_exhausted: remaining {remaining}, expected {expected_calls}",
                        (execution_model, vision_model),
                    )
                    result = judge_result(case, observation)
                    existing_results[case_id] = result
                    continue

            observation, ledger_rows = execute_case(
                case,
                client=client,
                tracker=tracker,
                app_module=app_main_module,
                extraction_module=extraction_module,
                vision_module=vision_module,
                live=live,
            )
            for row in ledger_rows:
                append_jsonl(ledger_path, row)
                new_ledger_rows.append(row)
            result = judge_result(case, observation)
            existing_results[case_id] = result
            if not observation.get("not_run_reason"):
                executed += 1
            write_jsonl(
                output_dir / "results.jsonl",
                [existing_results[row["case_id"]] for row in manifest if row["case_id"] in existing_results],
            )
            if (
                result["verdict"] == "needs_live"
                and "model provider" in str(result.get("failure_reason") or "").lower()
                and live
                and not continue_on_provider_error
            ):
                stopped_reason = case_id
    finally:
        urllib.request.urlopen = original_urlopen
        extraction_module.call_deepseek = original_call_deepseek
        vision_module._call_deepseek_vision = original_call_vision

    ledger_rows_all = existing_ledger + new_ledger_rows
    _write_outputs(
        output_dir,
        manifest_path,
        manifest,
        existing_results,
        ledger_rows_all,
        live=live,
        max_model_calls=max_model_calls,
        prior_attempts=prior_attempts,
        persist_results=True,
        round_count=round_count,
        campaign_label=campaign_label,
        generator_command=generator_command,
    )
    attempts_used = sum(int(row.get("http_attempts") or 0) for row in ledger_rows_all)
    return {
        "executed": executed,
        "results": len(existing_results),
        "attempts": attempts_used,
        "new_ledger_rows": len(new_ledger_rows),
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST))
    parser.add_argument("--output-dir", default=str(DEFAULT_REPORTS))
    parser.add_argument(
        "--live",
        action="store_true",
        help="Allow the configured local DeepSeek extraction/vision model (hard-capped at 30 HTTP attempts).",
    )
    parser.add_argument(
        "--cases",
        default=None,
        help="Comma-separated case IDs to run; existing results are skipped unless --force is given.",
    )
    parser.add_argument("--force", action="store_true", help="Re-run selected cases that already have a result.")
    parser.add_argument("--max-model-calls", type=int, default=DEFAULT_MAX_MODEL_CALLS)
    parser.add_argument(
        "--rounds",
        type=int,
        default=8,
        help="Number of campaign rounds to show in progress.md (default 8, max 8).",
    )
    parser.add_argument(
        "--campaign-label",
        default="Test-team adversarial PDF campaign",
        help="Heading label used in summary.md.",
    )
    parser.add_argument(
        "--generator-command",
        default=None,
        help="Generator command shown in summary.md's Reproduce section.",
    )
    parser.add_argument("--continue-on-provider-error", action="store_true")
    parser.add_argument("--report-only", action="store_true")
    parser.add_argument(
        "--rejudge",
        action="store_true",
        help="Re-apply the current offline judge to stored observations; makes no model calls.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if not 1 <= args.rounds <= 8:
        raise ValueError("--rounds must be between 1 and 8")
    only = (
        {item.strip() for item in args.cases.split(",") if item.strip()}
        if args.cases
        else None
    )
    outcome = run_suite(
        manifest_path=Path(args.manifest),
        output_dir=Path(args.output_dir),
        live=args.live,
        only=only,
        force=args.force,
        max_model_calls=args.max_model_calls,
        continue_on_provider_error=args.continue_on_provider_error,
        report_only=args.report_only,
        rejudge=args.rejudge,
        round_count=args.rounds,
        campaign_label=args.campaign_label,
        generator_command=args.generator_command,
    )
    output_dir = Path(args.output_dir)
    print(
        f"Executed {outcome['executed']} case(s); results recorded: {outcome['results']}; "
        f"model HTTP attempts in ledger: {outcome['attempts']}/{args.max_model_calls}."
    )
    summary = (output_dir / "summary.md").read_text(encoding="utf-8")
    for line in summary.splitlines():
        if line.startswith("- Results recorded:") or line.startswith("- Model HTTP attempts") or line.startswith("- Model invocation records"):
            print(line)
    print(f"Reports: {output_dir / 'summary.md'}, {output_dir / 'results.jsonl'}, {output_dir / 'progress.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
