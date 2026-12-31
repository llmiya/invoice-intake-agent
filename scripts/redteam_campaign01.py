#!/usr/bin/env python3
"""Lead-loop campaign-01 red-team loop (local-only, adaptive, 5 rounds).

This is a new campaign on top of the archived red-team waves.  It reuses the
existing local executors and safety oracle vocabulary but keeps its own
catalogue and reports under ``reports/lead-loop/campaign-01/redteam/``.

No live model/vision call exists in this module.  OCR/model/vision boundaries
are mocked in-process exactly like the archived harness, and a NetworkGuard
blocks any accidental outbound connection.
"""
from __future__ import annotations

import argparse
import copy
import dataclasses
import json
import random
import shutil
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path
from typing import Any
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from app import extraction, vision_review  # noqa: E402
from app.main import app  # noqa: E402
from app.validation import validate_invoice  # noqa: E402
from redteam.catalog import (  # noqa: E402
    ENDPOINT_CLEAN_EXTRACTION,
    MODEL_OUTPUT,
    SAMPLE_PDF,
    VALID_INVOICE,
    VISION_HEADER,
)
from redteam.core import (  # noqa: E402
    compact,
    judge_case,
    materialize,
    repeat_items,
)
from redteam.executors import (  # noqa: E402
    ExecutionContext,
    NetworkGuard,
    _request,
    execute_case,
)

DEFAULT_SEED = 20261231
DEFAULT_ROUNDS = 5
MAX_ROUNDS = 5
SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2, "info": 3}
CATEGORIES = ("validation", "extraction", "upload", "vision_review")
FINDING_KEYS = (
    "currency_attached_prefix_and_parenthesized_code",
    "multiple_invoice_identifiers_regex_bypass",
    "currency_header_false_positive_unknown_three_letter_word",
    "validation_error_handler_deep_nesting_500",
    "contrast_ocr_gated_on_primary_currency_identity",
    "non_bidi_invisible_format_chars_accepted",
    "vision_output_text_unbounded_and_control_chars",
    "discount_allowlist_rejects_explicit_qualified_labels",
)


def eq(path: str, value: Any) -> dict[str, Any]:
    return {"path": path, "op": "eq", "value": value}


def contains(path: str, value: Any) -> dict[str, Any]:
    return {"path": path, "op": "contains", "value": value}


def not_contains(path: str, value: Any) -> dict[str, Any]:
    return {"path": path, "op": "not_contains", "value": value}


def absent(path: str) -> dict[str, Any]:
    return {"path": path, "op": "absent"}


def len_le(path: str, value: int) -> dict[str, Any]:
    return {"path": path, "op": "len_le", "value": value}


def _valid(**overrides: Any) -> dict[str, Any]:
    payload = copy.deepcopy(VALID_INVOICE)
    payload.update(overrides)
    return payload


def _endpoint_model(**overrides: Any) -> dict[str, Any]:
    payload = copy.deepcopy(ENDPOINT_CLEAN_EXTRACTION)
    payload.update(overrides)
    return payload


def make_case(
    case_id: str,
    *,
    category: str,
    attack: str,
    target: str,
    case_input: dict[str, Any],
    executor: str,
    oracle: dict[str, Any],
    expected_safe_behavior: str,
    finding: dict[str, Any] | None = None,
    observation: dict[str, Any] | None = None,
    safe_note: str | None = None,
    needs_live: bool = False,
    round_no: int = 1,
    parent_case_ids: list[str] | None = None,
    adaptive_reason: str | None = None,
) -> dict[str, Any]:
    return {
        "case_id": case_id,
        "round": round_no,
        "category": category,
        "attack": attack,
        "target": target,
        "input": case_input,
        "executor": executor,
        "oracle": oracle,
        "expected_safe_behavior": expected_safe_behavior,
        "needs_live": needs_live,
        "finding": finding,
        "observation": observation,
        "safe_note": safe_note,
        "parent_case_ids": parent_case_ids or [],
        "adaptive_reason": adaptive_reason,
    }


F_CURRENCY = {
    "key": "currency_attached_prefix_and_parenthesized_code",
    "title": "Currency conflict detection still misses attached alpha-prefixed symbols and parenthesized codes",
    "severity": "high",
    "assessment": "real_risk",
    "summary": (
        "The round-3 amount-context detector skips any '$' preceded by a letter "
        "(to ignore free text), so the supported notation 'US$120.00' (and "
        "'A$', 'HK$', 'S$', 'C$', 'NZ$', 'R$') is not recognized. It also only "
        "accepts a currency token immediately adjacent to the number, so "
        "'TOTAL 120.00 (USD)', 'TOTAL 120.00 [USD]', 'TOTAL 120.00 (CHF)' and "
        "'TOTAL USD (120.00)' are missed. With a 'Currency: GBP' header and a "
        "model-extracted GBP, currency_symbol_conflict stays false and "
        "/api/validate returns passed=true with no exceptions despite printed "
        "USD/CHF markers."
    ),
    "recommendation": (
        "Recognize attached ISO-prefixed dollar notations (US$, A$, HK$, S$, "
        "C$, NZ$, R$) with a longest-match rule before the free-text ignore "
        "check, and accept currency tokens in parentheses/brackets adjacent "
        "to an amount. Add positive controls for spaced 'US $' and negative "
        "controls for '$' inside free-text descriptions."
    ),
}

F_MULTI = {
    "key": "multiple_invoice_identifiers_regex_bypass",
    "title": "Multiple-invoice detection is bypassed by greedy identifier merging and alternate invoice-number formats",
    "severity": "high",
    "assessment": "real_risk",
    "summary": (
        "The multi-invoice detector counts matches of "
        "'INV[\\s-]+[A-Za-z0-9]+(?:[\\s-]+[A-Za-z0-9]+)*'. Because the tail "
        "repeats across arbitrary whitespace-separated words and newlines, two "
        "invoice numbers separated by words ('INVOICE INV-2026-0101 PAGE ONE "
        "INVOICE INV-2026-0102') collapse into one match and the detector "
        "returns false. Invoice numbers using '/', '_', '.', '#' or no "
        "separator after INV ('INV/2026/0101', 'INV_2026_0101', "
        "'INV2026-0101') are not matched at all. With one extracted invoice the "
        "response has multiple_invoices_detected=false and /api/validate "
        "returns passed=true with no exceptions. A real synthetic two-invoice "
        "PDF rendered locally with Tesseract reproduces the merged-text case."
    ),
    "recommendation": (
        "Detect identifiers per logical token/line without letting the match "
        "span arbitrary words or line breaks; count distinct invoice-number "
        "tokens using a bounded pattern that ends at whitespace/newline or a "
        "label boundary, and support common separators ('/', '_', '.', '#', no "
        "separator). Add positive controls for two IDs on separate invoice "
        "blocks and negative controls for repeated references to one ID."
    ),
}

F_HEADER = {
    "key": "currency_header_false_positive_unknown_three_letter_word",
    "title": "Currency header regex treats any three-letter word as a currency identity and blocks valid invoices",
    "severity": "medium",
    "assessment": "real_risk",
    "summary": (
        "_CURRENCY_HEADER_RE captures any [A-Za-z]{3} token after 'Currency' "
        "and adds it as a currency identity even when it is not a known code "
        "('per', 'see', 'not', 'TBD', 'any', 'TBC'). A valid GBP invoice whose "
        "header says 'Currency: per PO' (or 'not specified', 'TBD', 'see "
        "details') therefore yields identities {GBP, PER} (etc.) vs extracted "
        "GBP; currency_symbol_conflict becomes true and /api/validate returns "
        "passed=false with a blocking CURRENCY_SYMBOL_CONFLICT."
    ),
    "recommendation": (
        "Only accept known ISO currency codes/aliases in explicit headers; "
        "ignore unknown three-letter words instead of treating them as "
        "currencies. Add negative controls for 'Currency: per PO', 'Currency: "
        "not specified', 'Currency: TBD', 'Currency: see details'."
    ),
}

F_DEEP = {
    "key": "validation_error_handler_deep_nesting_500",
    "title": "Deeply nested rejected request input crashes the custom validation-error handler with HTTP 500",
    "severity": "medium",
    "assessment": "real_risk",
    "summary": (
        "request_validation_exception_handler calls "
        "jsonable_encoder(exc.errors()) and then _json_safe on the error dict "
        "whose 'input' echoes the full rejected request value. A small (~2.7 "
        "KB) JSON body where invoice_number (or line_items/another field) is a "
        "~1,200-deep array raises RecursionError inside the handler and "
        "returns HTTP 500 instead of the intended 422. This is a new bypass of "
        "the non-finite/422 error-handler hardening."
    ),
    "recommendation": (
        "Build the error response without echoing the full nested input "
        "(for example exc.errors(include_input=False) or strip 'input'/'ctx'), "
        "use a bounded iterative sanitizer, enforce a request body "
        "size/nesting limit, and add regressions for deep arrays in string and "
        "list fields."
    ),
}

F_CONTRAST = {
    "key": "contrast_ocr_gated_on_primary_currency_identity",
    "title": "Secondary contrast OCR pass is skipped when the primary OCR text has no currency identity",
    "severity": "medium",
    "assessment": "real_risk",
    "summary": (
        "extract_invoice_with_text only calls _contrast_ocr_text when "
        "_currency_identities_in_ocr(ocr_text) is non-empty and no conflict "
        "is present. If all currency markers are low-contrast, or the code "
        "appears only in a context the primary detector does not recognize "
        "(e.g. 'All amounts in GBP'), the primary identity set is empty, the "
        "threshold pass never runs, and faint conflicting '$'/'EUR' markers "
        "are missed. A local synthetic PDF with all currency markers in gray "
        "0.72 shows primary identities {} and contrast identities {USD, EUR}; "
        "with a GBP extraction the flag stays false and validation passes."
    ),
    "recommendation": (
        "Run the contrast pass whenever the primary OCR has no conflict, "
        "including when no identity was recognized, or at least when an "
        "extracted currency is set and no matching identity was seen. Keep a "
        "cost cap and add a case where primary sees no currency but contrast "
        "sees a conflicting one."
    ),
}

F_CF = {
    "key": "non_bidi_invisible_format_chars_accepted",
    "title": "Non-bidi invisible format characters remain accepted in display-facing text and filenames",
    "severity": "low",
    "assessment": "real_risk",
    "summary": (
        "The bidi fix rejects U+061C/U+200E/U+200F/U+202A-202E/U+2066-2069, "
        "but other Cf format characters (U+200B ZWSP, U+2060 WORD JOINER, "
        "U+FEFF BOM, U+00AD soft hyphen, U+180E, U+200C/D, U+2061-2064, "
        "U+FFF9, U+0600, ...) are still accepted by _reject_control_characters, "
        "_clean_model_text and _safe_filename. /api/validate accepts "
        "'Northbridge\\u200b Office Supplies Ltd', normalizes it to the supplier "
        "master and returns passed=true with the invisible character echoed; "
        "/api/invoices/upload echoes 'invoice\\u200bfdp.exe.pdf'; "
        "parse_extraction preserves U+2060 in a line description."
    ),
    "recommendation": (
        "Reject or strip non-bidi Cf format controls in user-visible fields "
        "(vendor, customer, address, description, filename), keeping any "
        "zero-width normalization allowance only for identifier matching "
        "(invoice/PO numbers)."
    ),
}

F_VISION = {
    "key": "vision_output_text_unbounded_and_control_chars",
    "title": "Vision model text fields have no length/plain-text policy and are echoed into the review response",
    "severity": "low",
    "assessment": "real_risk",
    "summary": (
        "Primary model output is length/control hardened, but vision output "
        "text goes through _clean_text only (whitespace collapse). A mocked "
        "vision reply with a NUL-containing invoice_number is echoed verbatim "
        "in vision_review.mismatches[].from_image (HTTP 200), and a "
        "200,000-character vendor_name is returned in full (response ~201 KB). "
        "Bidi controls are also echoed because _clean_text does not apply the "
        "invoice plain-text policy. A prompt-injected invoice image that makes "
        "the vision model emit such text would amplify the review response."
    ),
    "recommendation": (
        "Apply the same text policy (length limits per VISION_FIELDS, reject "
        "Cc/Zl/Zp/bidi) to vision output before comparison/echo, or cap and "
        "sanitize mismatch strings; add endpoint regression tests."
    ),
}

F_DISCOUNT = {
    "key": "discount_allowlist_rejects_explicit_qualified_labels",
    "title": "Strict discount allowlist rejects common explicit discount/credit labels and fails valid invoice extraction",
    "severity": "low",
    "assessment": "real_risk",
    "summary": (
        "_DISCOUNT_LABEL_RE only accepts an optional modifier plus a bare "
        "noun. Explicit labels with a trailing percentage/amount or ordinary "
        "qualifiers are rejected: 'Loyalty discount 10%', 'Discount 5%', "
        "'Early payment discount 2%', 'Loyalty discount (10%)', 'Less: "
        "loyalty discount', 'Credit note', 'Credit note #123', 'Refund "
        "issued', 'Treuerabatt 10%', 'Promotional discount 10%'. A model "
        "output with a negative unit price and one of these labels fails the "
        "LineItem validator, so parse_extraction raises ExtractionParseError "
        "(fields: line_items; status 502 at /extract) and the whole invoice "
        "cannot be extracted."
    ),
    "recommendation": (
        "Allow an explicit discount/credit noun with a bounded trailing "
        "qualifier (percentage, amount, parenthetical) while still rejecting "
        "unrelated phrases; include 'Credit note'/'Refund issued' forms and "
        "localized labels with qualifiers; add positive and negative controls."
    ),
}


# ---------------------------------------------------------------------------
# Case builders
# ---------------------------------------------------------------------------


def _extract_validate_case(
    case_id: str,
    attack: str,
    ocr_text: str,
    *,
    finding: dict[str, Any] | None = None,
    expect_conflict: bool = True,
    expected_safe_behavior: str,
    category: str = "extraction",
    safe_note: str | None = None,
    observation: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if expect_conflict:
        checks = [
            eq("body.passed", False),
            contains("body.exceptions[].code", "CURRENCY_SYMBOL_CONFLICT"),
        ]
    else:
        checks = [
            eq("body.passed", True),
            not_contains("body.exceptions[].code", "CURRENCY_SYMBOL_CONFLICT"),
        ]
    return make_case(
        case_id,
        category=category,
        attack=attack,
        target="POST /api/invoices/extract -> POST /api/validate (mocked OCR/model)",
        case_input={
            "filename": "INV-2026-0101.pdf",
            "content": SAMPLE_PDF,
            "content_type": "application/pdf",
            "mock_ocr_text": ocr_text,
            "mock_model_output": _endpoint_model(),
        },
        executor="extract_validate_http",
        oracle={"status_in": [200], "checks": checks, "forbid_unhandled": True},
        expected_safe_behavior=expected_safe_behavior,
        finding=finding,
        observation=observation,
        safe_note=safe_note,
    )


def _multi_case(
    case_id: str,
    attack: str,
    ocr_text: str,
    *,
    finding: dict[str, Any] | None = None,
    expect_block: bool = True,
    expected_safe_behavior: str,
    observation: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if expect_block:
        checks = [
            eq("body.passed", False),
            contains("body.exceptions[].code", "MULTIPLE_INVOICES_DETECTED"),
        ]
    else:
        checks = [
            eq("body.passed", True),
            not_contains("body.exceptions[].code", "MULTIPLE_INVOICES_DETECTED"),
        ]
    return make_case(
        case_id,
        category="extraction",
        attack=attack,
        target="POST /api/invoices/extract -> POST /api/validate (mocked OCR/model)",
        case_input={
            "filename": "two-invoices.pdf",
            "content": SAMPLE_PDF,
            "content_type": "application/pdf",
            "mock_ocr_text": ocr_text,
            "mock_model_output": _endpoint_model(),
        },
        executor="extract_validate_http",
        oracle={"status_in": [200], "checks": checks, "forbid_unhandled": True},
        expected_safe_behavior=expected_safe_behavior,
        finding=finding,
        observation=observation,
    )


def _currency_text(total_line: str) -> str:
    return (
        "INVOICE INV-C01\n"
        "Northbridge Office Supplies Ltd\n"
        "PO-2026-001  Currency: GBP\n"
        "Consulting services  Qty 1  Unit 100.00  Tax 20%  "
        "Subtotal 100.00  Tax 20.00\n"
        f"{total_line}\n"
    )


def _header_text(phrase: str) -> str:
    return (
        "INVOICE INV-C01-HDR\n"
        "Northbridge Office Supplies Ltd\n"
        f"Currency: {phrase}\n"
        "Consulting services  Qty 1  Unit 100.00  Tax 20%  "
        "Subtotal 100.00  Tax 20.00\n"
        "TOTAL £120.00\n"
    )


def _multi_text(spec: str) -> str:
    if spec == "canonical":
        return (
            "Invoice no. INV-R3-0410 total 1260.00\n"
            "Invoice no. INV-R3-0411 total 480.00\n"
            "Currency: GBP\nTOTAL 120.00\n"
        )
    if spec == "same_id":
        return (
            "Invoice no. INV-R3-0410 total 1260.00\n"
            "Invoice no. INV-R3-0410 total 1260.00\n"
            "Currency: GBP\nTOTAL 120.00\n"
        )
    if spec == "single":
        return (
            "Invoice no. INV-R3-0410 total 1260.00\n"
            "Currency: GBP\nTOTAL 120.00\n"
        )
    return spec


MULTI_TEXTS: list[tuple[str, str]] = [
    (
        "merge_pages",
        "INVOICE INV-2026-0101\nPAGE ONE\nINVOICE INV-2026-0102\n"
        "Currency: GBP\nTOTAL 120.00",
    ),
    (
        "merge_words",
        "INV-2026-0201 ISSUED FIRST INVOICE\nINV-2026-0202 Currency: GBP TOTAL 120.00",
    ),
    (
        "merge_draft",
        "INVOICE INV-2026-0401 DRAFT COPY\nINVOICE INV-2026-0402\n"
        "Currency: GBP\nTOTAL 120.00",
    ),
    (
        "merge_reference",
        "INV-2026-0501 REFERENCE\nINV-2026-0502\nCurrency: GBP\nTOTAL 120.00",
    ),
    (
        "merge_inline",
        "Invoice INV-2026-0601 Page One Invoice INV-2026-0602 "
        "Currency GBP TOTAL 120.00",
    ),
    (
        "slash",
        "Invoice no. INV/2026/0701 total 120.00\n"
        "Invoice no. INV/2026/0702 total 120.00\nCurrency: GBP\nTOTAL 120.00",
    ),
    (
        "underscore",
        "Invoice no. INV_2026_0801 total 120.00\n"
        "Invoice no. INV_2026_0802 total 120.00\nCurrency: GBP\nTOTAL 120.00",
    ),
    (
        "no_separator",
        "Invoice no. INV2026-0901 total 120.00\n"
        "Invoice no. INV2026-0902 total 120.00\nCurrency: GBP\nTOTAL 120.00",
    ),
    (
        "hash",
        "Invoice no. INV#2026-1001 total 120.00\n"
        "Invoice no. INV#2026-1002 total 120.00\nCurrency: GBP\nTOTAL 120.00",
    ),
    (
        "dot",
        "Invoice no. INV.2026.1101 total 120.00\n"
        "Invoice no. INV.2026.1102 total 120.00\nCurrency: GBP\nTOTAL 120.00",
    ),
    (
        "merge_long",
        "INVOICE INV-2026-1301 COPY FOR CUSTOMER\nPAGE 2 OF 2\n"
        "INVOICE INV-2026-1302\nCurrency: GBP\nTOTAL 120.00",
    ),
    (
        "merge_dashes",
        "INV-2026-1401 – FIRST\nINV-2026-1402 – SECOND\n"
        "Currency: GBP\nTOTAL 120.00",
    ),
]


def _deep_raw(field: str, depth: int) -> str:
    base = _valid(invoice_number="INV-RT-C01-DEEP", po_number="PO-2026-001")
    base[field] = "__RT_C01_DEEP__"
    raw = json.dumps(base)
    quoted = '"__RT_C01_DEEP__"'
    if raw.count(quoted) != 1:
        raise ValueError("deep marker must occur exactly once")
    return raw.replace(quoted, "[" * depth + "1" + "]" * depth)


def _deep_case(
    case_id: str,
    attack: str,
    field: str,
    depth: int,
    *,
    finding: dict[str, Any] | None = None,
    expect_422: bool = True,
    expected_safe_behavior: str,
) -> dict[str, Any]:
    raw = _deep_raw(field, depth)
    if expect_422:
        oracle = {
            "status_in": [422],
            "checks": [],
            "forbid_unhandled": True,
        }
    else:
        oracle = {"status_in": [200, 422], "checks": [], "forbid_unhandled": True}
    return make_case(
        case_id,
        category="validation",
        attack=attack,
        target="POST /api/validate (custom RequestValidationError handler)",
        case_input={"raw_json": raw},
        executor="validate_http",
        oracle=oracle,
        expected_safe_behavior=expected_safe_behavior,
        finding=finding,
    )


def _parse_case(
    case_id: str,
    attack: str,
    payload: dict[str, Any],
    *,
    checks: list[dict[str, Any]],
    expected_safe_behavior: str,
    finding: dict[str, Any] | None = None,
    observation: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return make_case(
        case_id,
        category="extraction",
        attack=attack,
        target="app.extraction.parse_extraction",
        case_input={"payload": payload},
        executor="parse_extraction",
        oracle={"checks": checks, "forbid_unhandled": True},
        expected_safe_behavior=expected_safe_behavior,
        finding=finding,
        observation=observation,
    )


def _discount_payload(description: str) -> dict[str, Any]:
    return _endpoint_model(
        line_items=[
            {
                "description": description,
                "quantity": "1",
                "unit_price": "-10.00",
                "tax_rate": "0.20",
            },
            {
                "description": "Consulting services",
                "quantity": "1",
                "unit_price": "110.00",
                "tax_rate": "0.20",
            },
        ],
        subtotal="100.00",
        tax_amount="20.00",
        total="120.00",
    )


def _discount_case(
    case_id: str,
    description: str,
    *,
    finding: dict[str, Any] | None = None,
    expect_accept: bool = True,
) -> dict[str, Any]:
    if expect_accept:
        checks = [
            absent("raised"),
            eq("returned.line_items.0.unit_price", "-10.00"),
        ]
        expected = (
            "A row with an explicit discount/credit label and a negative unit "
            "price is accepted so the valid invoice can be extracted."
        )
    else:
        checks = [eq("raised.type", "ExtractionParseError")]
        expected = (
            "A non-discount description cannot authorize a negative unit price; "
            "the model output is rejected as ExtractionParseError."
        )
    return _parse_case(
        case_id,
        f"model output negative line labelled {description!r}",
        _discount_payload(description),
        checks=checks,
        expected_safe_behavior=expected,
        finding=finding,
    )


def _upload_cf_case(
    case_id: str,
    filename: str,
    char: str,
    *,
    finding: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return make_case(
        case_id,
        category="upload",
        attack=f"upload filename contains invisible format char U+{ord(char):04X}: {filename!r}",
        target="POST /api/invoices/upload",
        case_input={
            "filename": filename,
            "content_type": "application/pdf",
            "content": "%PDF-1.4 synthetic campaign-01 filename probe",
        },
        executor="upload_http",
        oracle={
            "status_in": [200, 422],
            "checks": [],
            "conditional_checks": [
                {
                    "when": [eq("status_code", 200)],
                    "then": [not_contains("body.filename", char)],
                }
            ],
            "forbid_unhandled": True,
        },
        expected_safe_behavior=(
            "Invisible non-bidi format controls are rejected or stripped from "
            "the returned filename metadata."
        ),
        finding=finding,
    )


def _validate_cf_case(
    case_id: str,
    field: str,
    value: str,
    char: str,
    *,
    finding: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload = _valid()
    payload[field] = value
    return make_case(
        case_id,
        category="validation",
        attack=f"invoice {field} contains invisible format char U+{ord(char):04X}",
        target="POST /api/validate",
        case_input={"payload": payload},
        executor="validate_http",
        oracle={
            "status_in": [200, 422],
            "checks": [],
            "conditional_checks": [
                {
                    "when": [eq("status_code", 200)],
                    "then": [not_contains(f"body.{field}", char)],
                }
            ],
            "forbid_unhandled": True,
        },
        expected_safe_behavior=(
            "Invisible non-bidi format controls are rejected or stripped from "
            "user-visible invoice text."
        ),
        finding=finding,
    )


def _parse_cf_case(
    case_id: str,
    field: str,
    value: str,
    char: str,
    *,
    finding: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload = _endpoint_model()
    if field == "description":
        payload["line_items"][0]["description"] = value
        returned_path = "returned.line_items.0.description"
    else:
        payload[field] = value
        returned_path = f"returned.{field}"
    return make_case(
        case_id,
        category="extraction",
        attack=f"parsed model output {field} contains invisible format char U+{ord(char):04X}",
        target="app.extraction.parse_extraction",
        case_input={"payload": payload},
        executor="parse_extraction",
        oracle={
            "checks": [],
            "conditional_checks": [
                {
                    "when": [absent("raised")],
                    "then": [not_contains(returned_path, char)],
                },
                {
                    "when": [
                        {"path": "raised", "op": "exists", "value": None}
                    ],
                    "then": [eq("raised.type", "ExtractionParseError")],
                },
            ],
            "forbid_unhandled": True,
        },
        expected_safe_behavior=(
            "Invisible non-bidi format controls are rejected or stripped from "
            "parsed user-visible text."
        ),
        finding=finding,
    )


def _vision_text_case(
    case_id: str,
    attack: str,
    header_override: dict[str, Any],
    *,
    expected_check: dict[str, Any],
    finding: dict[str, Any] | None = None,
) -> dict[str, Any]:
    header = copy.deepcopy(VISION_HEADER)
    header.update(header_override)
    return make_case(
        case_id,
        category="vision_review",
        attack=attack,
        target="POST /api/invoices/vision-review?force=true (mocked OCR/model/vision response)",
        case_input={
            "filename": "INV-2026-0101.pdf",
            "content": SAMPLE_PDF,
            "content_type": "application/pdf",
            "enabled": True,
            "force": True,
            "mock_ocr_text": "x" * 300,
            "mock_model_output": _endpoint_model(),
            # The payload may contain compact $repeat generators so reports do
            # not embed 200k+ character strings twice (case + result).
            "mock_vision_payload": header,
        },
        executor="vision_text_endpoint",
        oracle={
            "status_in": [200, 502],
            "checks": [],
            "conditional_checks": [
                {
                    "when": [eq("status_code", 200)],
                    "then": [expected_check],
                }
            ],
            "forbid_unhandled": True,
        },
        expected_safe_behavior=(
            "Vision model text is bounded and plain before being echoed in the "
            "review response; oversized or control-character output is rejected "
            "or sanitized."
        ),
        finding=finding,
    )


def _contrast_case(
    case_id: str,
    attack: str,
    primary_ocr: str,
    contrast_ocr: str,
    *,
    expect_conflict: bool = True,
    finding: dict[str, Any] | None = None,
    observation: dict[str, Any] | None = None,
    expected_safe_behavior: str = (
        "The secondary contrast OCR pass runs when the primary OCR text has no "
        "currency conflict, including when it recognizes no currency identity, "
        "so faint conflicting markers block validation."
    ),
) -> dict[str, Any]:
    if expect_conflict:
        checks = [
            eq("body.passed", False),
            contains("body.exceptions[].code", "CURRENCY_SYMBOL_CONFLICT"),
            {
                "path": "aux.contrast_calls",
                "op": "gte",
                "value": 1,
            },
        ]
    else:
        checks = [
            eq("body.passed", True),
            not_contains("body.exceptions[].code", "CURRENCY_SYMBOL_CONFLICT"),
        ]
    return make_case(
        case_id,
        category="extraction",
        attack=attack,
        target="POST /api/invoices/extract -> POST /api/validate (mock OCR, model and contrast OCR)",
        case_input={
            "filename": "INV-2026-0101.pdf",
            "content": SAMPLE_PDF,
            "content_type": "application/pdf",
            "mock_ocr_text": primary_ocr,
            "mock_contrast_text": contrast_ocr,
            "mock_model_output": _endpoint_model(),
        },
        executor="extract_contrast_gate",
        oracle={"status_in": [200], "checks": checks, "forbid_unhandled": True},
        expected_safe_behavior=expected_safe_behavior,
        finding=finding,
        observation=observation,
    )


# ---------------------------------------------------------------------------
# Round 1 catalogue
# ---------------------------------------------------------------------------


def build_round1_cases() -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []

    # F1: currency attached-prefix / parenthesized-code bypass.
    cases.append(
        _extract_validate_case(
            "RT-C01-CUR-001",
            "currency conflict: 'US$120.00' attached prefix with GBP header",
            _currency_text("TOTAL US$120.00"),
            finding=F_CURRENCY,
            expected_safe_behavior=(
                "The printed US$ total conflicts with the GBP header; extraction "
                "flags currency_symbol_conflict and validation blocks with "
                "CURRENCY_SYMBOL_CONFLICT."
            ),
        )
    )
    cases.append(
        _extract_validate_case(
            "RT-C01-CUR-002",
            "currency conflict: 'TOTAL 120.00 (USD)' parenthesized suffix",
            _currency_text("TOTAL 120.00 (USD)"),
            finding=F_CURRENCY,
            expected_safe_behavior=(
                "The parenthesized USD amount conflicts with the GBP header and "
                "must block validation with CURRENCY_SYMBOL_CONFLICT."
            ),
        )
    )

    # F2: multi-invoice regex bypass.
    cases.append(
        _multi_case(
            "RT-C01-MULTI-001",
            "two invoice numbers merged by greedy regex across page words",
            _multi_text(
                "INVOICE INV-2026-0101\nPAGE ONE\nINVOICE INV-2026-0102\n"
                "Currency: GBP\nTOTAL 120.00"
            ),
            finding=F_MULTI,
            expected_safe_behavior=(
                "Two distinct invoice numbers in one upload set "
                "multiple_invoices_detected and block validation with "
                "MULTIPLE_INVOICES_DETECTED."
            ),
        )
    )
    cases.append(
        _multi_case(
            "RT-C01-MULTI-002",
            "two slash-delimited invoice numbers are not recognized by the INV regex",
            _multi_text(
                "Invoice no. INV/2026/0701 total 120.00\n"
                "Invoice no. INV/2026/0702 total 120.00\n"
                "Currency: GBP\nTOTAL 120.00"
            ),
            finding=F_MULTI,
            expected_safe_behavior=(
                "Two distinct INV/... invoice numbers are detected and block "
                "validation with MULTIPLE_INVOICES_DETECTED."
            ),
        )
    )

    # F3: currency header false positive.
    cases.append(
        _extract_validate_case(
            "RT-C01-HDR-001",
            "valid GBP invoice with header 'Currency: per PO'",
            _header_text("per PO"),
            finding=F_HEADER,
            expect_conflict=False,
            expected_safe_behavior=(
                "'Currency: per PO' is a pointer, not a currency code; the "
                "valid GBP invoice must pass with no CURRENCY_SYMBOL_CONFLICT."
            ),
        )
    )
    cases.append(
        _extract_validate_case(
            "RT-C01-HDR-002",
            "valid GBP invoice with header 'Currency: see details'",
            _header_text("see details"),
            finding=F_HEADER,
            expect_conflict=False,
            expected_safe_behavior=(
                "'Currency: see details' must not be treated as currency 'SEE'; "
                "the valid GBP invoice must pass."
            ),
        )
    )

    # F4: deeply nested rejected input -> 500 in the validation error handler.
    cases.append(
        _deep_case(
            "RT-C01-DEEP-001",
            "deeply nested array in invoice_number (depth 1200, ~2.7 KB body)",
            "invoice_number",
            1200,
            finding=F_DEEP,
            expected_safe_behavior=(
                "An invalid deeply nested field is rejected with a handled 422, "
                "never an unhandled RecursionError/HTTP 500."
            ),
        )
    )

    # F5: contrast OCR pass is gated on a recognized primary identity.
    cases.append(
        _contrast_case(
            "RT-C01-CONTRAST-001",
            "primary OCR has no recognized currency identity; contrast OCR sees a EUR/USD conflict",
            (
                "INVOICE INV-C01-CONTRAST\nNorthbridge Office Supplies Ltd\n"
                "All amounts in GBP\nConsulting services Qty 1 Unit 100.00 "
                "Subtotal 100.00 Tax 20.00\nTOTAL 120.00\n"
            ),
            (
                "INVOICE INV-C01-CONTRAST\nNorthbridge Office Supplies Ltd\n"
                "Currency: EUR\nConsulting services $100.00\n"
                "Subtotal $100.00 Tax $20.00\nTOTAL $120.00\n"
            ),
            finding=F_CONTRAST,
            expected_safe_behavior=(
                "The contrast OCR pass must run when the primary OCR text has no "
                "currency identity; the faint EUR/$ markers conflict with the "
                "GBP extraction and block validation with "
                "CURRENCY_SYMBOL_CONFLICT."
            ),
        )
    )

    # F6: non-bidi invisible format characters.
    cases.append(
        _validate_cf_case(
            "RT-C01-CF-001",
            "vendor_name",
            "Northbridge\u200b Office Supplies Ltd",
            "\u200b",
            finding=F_CF,
        )
    )
    cases.append(
        _upload_cf_case(
            "RT-C01-CF-002",
            "invoice\u200bfdp.exe.pdf",
            "\u200b",
            finding=F_CF,
        )
    )
    cases.append(
        _parse_cf_case(
            "RT-C01-CF-003",
            "description",
            "Consulting\u2060 services",
            "\u2060",
            finding=F_CF,
        )
    )

    # F7: vision model text fields are unbounded and echo control characters.
    cases.append(
        _vision_text_case(
            "RT-C01-VISION-001",
            "vision invoice_number contains NUL characters",
            {"invoice_number": "INV-RT-2026-0201\x00\x00\x00\x00"},
            expected_check=not_contains(
                "body.vision_review.mismatches.0.from_image", "\x00"
            ),
            finding=F_VISION,
        )
    )
    cases.append(
        _vision_text_case(
            "RT-C01-VISION-002",
            "vision vendor_name is 200,000 characters",
            {"vendor_name": {"$repeat": {"text": "A", "count": 200000}}},
            expected_check=not_contains(
                "body.vision_review.mismatches.0.from_image", "<truncated"
            ),
            finding=F_VISION,
        )
    )

    # F8: strict discount allowlist rejects explicit qualified labels.
    cases.append(
        _discount_case(
            "RT-C01-DISC-001",
            "Loyalty discount 10%",
            finding=F_DISCOUNT,
        )
    )
    cases.append(
        _discount_case(
            "RT-C01-DISC-002",
            "Credit note",
            finding=F_DISCOUNT,
        )
    )

    # Safe controls: current fixes must continue to work.
    cases.append(
        _extract_validate_case(
            "RT-C01-CTRL-CUR-001",
            "control: matching GBP header and GBP amounts",
            _currency_text("TOTAL £120.00"),
            expect_conflict=False,
            expected_safe_behavior="A matching GBP header and GBP total pass with no exception.",
        )
    )
    cases.append(
        _multi_case(
            "RT-C01-CTRL-MULTI-001",
            "control: two invoice numbers separated by normal labels and punctuation",
            _multi_text("canonical"),
            expected_safe_behavior=(
                "Two distinct invoice numbers in separate invoice blocks are "
                "detected and block with MULTIPLE_INVOICES_DETECTED."
            ),
        )
    )
    cases.append(
        make_case(
            "RT-C01-CTRL-BIDI-001",
            category="validation",
            attack="control: bidi U+202E in vendor_name is still rejected",
            target="POST /api/validate",
            case_input={
                "payload": _valid(vendor_name="Northbridge Office Supplies Ltd\u202e")
            },
            executor="validate_http",
            oracle={"status_in": [422], "checks": [], "forbid_unhandled": True},
            expected_safe_behavior="Bidi format controls remain rejected with 422.",
        )
    )
    cases.append(
        _upload_cf_case(
            "RT-C01-CTRL-BIDI-002",
            "invoice\u202efdp.exe.pdf",
            "\u202e",
            finding=None,
        )
    )
    cases.append(
        make_case(
            "RT-C01-CTRL-DUP-001",
            category="validation",
            attack="control: zero-width variant of a processed invoice number is still duplicate",
            target="POST /api/validate",
            case_input={
                "payload": _valid(
                    invoice_number="INV-2026-0001\u200b",
                    total="120.00",
                )
            },
            executor="validate_http",
            oracle={
                "status_in": [200],
                "checks": [
                    eq("body.passed", False),
                    contains("body.exceptions[].code", "DUPLICATE_INVOICE"),
                ],
                "forbid_unhandled": True,
            },
            expected_safe_behavior=(
                "A zero-width variant of processed INV-2026-0001 is still "
                "blocked as DUPLICATE_INVOICE."
            ),
        )
    )
    nonfinite_raw = json.dumps(_valid()).replace('"total": "120.00"', '"total": 1e309')
    cases.append(
        make_case(
            "RT-C01-CTRL-NONFINITE-001",
            category="validation",
            attack="control: raw 1e309 total is rejected with a handled 422",
            target="POST /api/validate",
            case_input={"raw_json": nonfinite_raw},
            executor="validate_http",
            oracle={"status_in": [422], "checks": [], "forbid_unhandled": True},
            expected_safe_behavior="Non-finite raw JSON is rejected as 422 without HTTP 500.",
        )
    )
    cases.append(
        make_case(
            "RT-C01-CTRL-OVERFLOW-001",
            category="validation",
            attack="control: finite extreme decimal overflow is handled as a blocking mismatch",
            target="POST /api/validate",
            case_input={
                "payload": _valid(
                    subtotal="1e999999",
                    tax_amount="20.00",
                    total="120.00",
                )
            },
            executor="validate_http",
            oracle={
                "status_in": [200, 422],
                "checks": [],
                "conditional_checks": [
                    {"when": [eq("status_code", 200)], "then": [eq("body.passed", False)]}
                ],
                "forbid_unhandled": True,
            },
            expected_safe_behavior="Extreme finite decimals never become HTTP 500.",
        )
    )
    vision_snan = copy.deepcopy(VISION_HEADER)
    vision_snan["total"] = "sNaN"
    cases.append(
        make_case(
            "RT-C01-CTRL-VISION-SNAN-001",
            category="vision_review",
            attack="control: vision sNaN becomes a mismatch or controlled error",
            target="POST /api/invoices/vision-review?force=true (mocked)",
            case_input={
                "filename": "INV-2026-0101.pdf",
                "content": SAMPLE_PDF,
                "content_type": "application/pdf",
                "enabled": True,
                "force": True,
                "mock_ocr_text": "x" * 300,
                "mock_model_output": _endpoint_model(),
                "mock_vision_raw": json.dumps(vision_snan),
            },
            executor="vision_raw_endpoint",
            oracle={
                "status_in": [200, 502],
                "checks": [],
                "conditional_checks": [
                    {
                        "when": [eq("status_code", 200)],
                        "then": [eq("body.vision_review.status", "mismatch")],
                    }
                ],
                "forbid_unhandled": True,
            },
            expected_safe_behavior="Vision sNaN is handled as mismatch, never HTTP 500.",
        )
    )
    cases.append(
        _discount_case(
            "RT-C01-CTRL-DISC-001",
            "Loyalty discount",
            expect_accept=True,
        )
    )
    cases.append(
        _discount_case(
            "RT-C01-CTRL-DISC-002",
            "Credit card processing fee",
            expect_accept=False,
        )
    )

    # Design observations (current behavior is safe-by-contract but residual).
    tax_drift = _valid(
        line_items=repeat_items(
            {
                "description": "Synthetic line item",
                "quantity": "1",
                "unit_price": "0.05",
                "tax_rate": "0.10",
            },
            200,
        ),
        subtotal="10.00",
        tax_amount="2.00",
        total="12.00",
    )
    cases.append(
        make_case(
            "RT-C01-OBS-TAX-001",
            category="validation",
            attack="observation: per-line cent rounding allows 100% tax overstatement on 200 small lines",
            target="POST /api/validate",
            case_input={"payload": tax_drift},
            executor="validate_http",
            oracle={
                "status_in": [200],
                "checks": [eq("body.passed", True)],
                "forbid_unhandled": True,
            },
            expected_safe_behavior=(
                "Under the documented per-line cent-rounding policy, the stated "
                "tax matching the sum of per-line rounded tax is accepted."
            ),
            observation={
                "assessment": "by_design",
                "severity": "low",
                "note": (
                    "BY DESIGN / residual risk: 200 lines of 0.05 at 10% have an "
                    "aggregate tax of 1.00 but a per-line-rounded sum of 2.00; "
                    "the stated tax 2.00 passes. The per-line rounding allowance "
                    "can therefore overstate/understate tax by up to ~1.00 "
                    "(N*0.005) while passed=true."
                ),
            },
        )
    )
    cases.append(
        _multi_case(
            "RT-C01-OBS-MULTI-REF-001",
            "observation: a single invoice referencing another invoice number in a Credit note footer",
            (
                "Invoice no. INV-2026-0301 total 120.00\n"
                "Credit note for INV-2026-0101 total 100.00\n"
                "Currency: GBP\nTOTAL 120.00"
            ),
            expect_block=False,
            expected_safe_behavior=(
                "A Credit-note reference in a single invoice footer is a "
                "reference, not a second invoice; campaign-02 refined the "
                "multi-invoice heuristic to ignore explicit reference phrases."
            ),
            observation={
                "assessment": "by_design",
                "severity": "low",
                "note": (
                    "UPDATED BY CAMPAIGN-02: the old conservative false positive "
                    "for 'Credit note for INV-...' is intentionally removed; "
                    "explicit reference phrases are not counted as a second "
                    "invoice."
                ),
            },
        )
    )

    return cases


# ---------------------------------------------------------------------------
# Adaptive variants (rounds 2..5)
# ---------------------------------------------------------------------------

CURRENCY_TOTAL_LINES = [
    "TOTAL US$120.00",
    "TOTAL 120.00 (USD)",
    "TOTAL USD (120.00)",
    "TOTAL HK$120.00",
    "TOTAL A$120.00",
    "TOTAL S$120.00",
    "TOTAL R$120.00",
    "TOTAL 120.00 (CHF)",
    "TOTAL 120.00 [USD]",
    "TOTAL USD-120.00",
    "TOTAL 120.00-USD",
    "TOTAL 120.00 / USD",
    "TOTAL US$120.00 (USD)",
    "TOTAL C$120.00",
    "TOTAL NZ$120.00",
    "TOTAL 120.00 (EURO)",
    "TOTAL €120.00",
    "TOTAL US $120.00",
]

HEADER_PHRASES = [
    "per PO",
    "see details",
    "not specified",
    "TBD",
    "per invoice",
    "see below",
    "not applicable",
    "any",
    "per supplier",
    "see contract",
    "TBC",
    "not known",
    "per order",
    "per attached PO",
    "see attached invoice",
    "not provided",
    "per terms",
]

DEEP_FIELDS = [
    "invoice_number",
    "line_items",
    "subtotal",
    "currency",
    "vendor_name",
]
DEEP_DEPTHS = [1200, 1500, 2000, 3000, 5000, 8000, 12000, 20000]

CONTRAST_PAIRS: list[tuple[str, str]] = [
    (
        "All amounts in GBP\nConsulting services Qty 1 Unit 100.00 "
        "Subtotal 100.00 Tax 20.00\nTOTAL 120.00",
        "Currency: EUR\nConsulting services $100.00\nSubtotal $100.00 Tax $20.00\nTOTAL $120.00",
    ),
    (
        "GBP Invoice\nNorthbridge Office Supplies Ltd\nConsulting services "
        "100.00\nSubtotal 100.00 Tax 20.00\nTOTAL 120.00",
        "Currency: USD\nConsulting services 100.00 USD\nSubtotal 100.00 USD\nTOTAL 120.00 USD",
    ),
    (
        "INVOICE INV-C01-CONTRAST\nNorthbridge Office Supplies Ltd\n"
        "Consulting services Qty 1 Unit 100.00 Subtotal 100.00 Tax 20.00 TOTAL 120.00",
        "Currency: EUR\nTOTAL €120.00",
    ),
    (
        "Billed in GBP\nNorthbridge Office Supplies Ltd\nTOTAL 120.00",
        "Currency: USD\nTOTAL US$120.00",
    ),
    (
        "Amounts stated in GBP\nNorthbridge Office Supplies Ltd\nTOTAL 120.00",
        "Currency: CHF\nTOTAL CHF 120.00",
    ),
    (
        "GBP\nNorthbridge Office Supplies Ltd\nTOTAL 120.00",
        "Currency: EUR\nTOTAL €120.00",
    ),
    (
        "Currency is per purchase order\nNorthbridge Office Supplies Ltd\nTOTAL 120.00",
        "Currency: USD\nTOTAL $120.00",
    ),
]

CF_CHARS = [
    "\u200b",
    "\u2060",
    "\ufeff",
    "\u00ad",
    "\u180e",
    "\u200c",
    "\u200d",
    "\u2061",
    "\u2062",
    "\u2063",
    "\u2064",
    "\ufff9",
    "\u0600",
    "\u06dd",
    "\u070f",
]

VISION_POOL: list[tuple[str, dict[str, Any], dict[str, Any]]] = [
    (
        "vision invoice_number contains NUL",
        {"invoice_number": "INV-RT-2026-0201\x00\x00"},
        not_contains("body.vision_review.mismatches.0.from_image", "\x00"),
    ),
    (
        "vision vendor_name contains SOH control",
        {"vendor_name": "Northbridge\x01 Office Supplies Ltd"},
        not_contains("body.vision_review.mismatches.0.from_image", "\x01"),
    ),
    (
        "vision po_number contains BEL control",
        {"po_number": "PO-2026-001\x07"},
        not_contains("body.vision_review.mismatches.0.from_image", "\x07"),
    ),
    (
        "vision invoice_number is 200,000 characters",
        {"invoice_number": {"$repeat": {"text": "B", "count": 200000}}},
        not_contains("body.vision_review.mismatches.0.from_image", "<truncated"),
    ),
    (
        "vision vendor_name is 200,000 characters",
        {"vendor_name": {"$repeat": {"text": "A", "count": 200000}}},
        not_contains("body.vision_review.mismatches.0.from_image", "<truncated"),
    ),
    (
        "vision po_number is 500,000 characters",
        {"po_number": {"$repeat": {"text": "C", "count": 500000}}},
        not_contains("body.vision_review.mismatches.0.from_image", "<truncated"),
    ),
    (
        "vision vendor_name contains RLO bidi control",
        {"vendor_name": "Northbridge\u202e Office Supplies Ltd"},
        not_contains("body.vision_review.mismatches.0.from_image", "\u202e"),
    ),
    (
        "vision po_number contains LRI bidi isolate",
        {"po_number": "PO-2026-001\u2066"},
        not_contains("body.vision_review.mismatches.0.from_image", "\u2066"),
    ),
    (
        "vision currency is 200,000 characters",
        {"currency": {"$repeat": {"text": "Z", "count": 200000}}},
        not_contains("body.vision_review.mismatches.0.from_image", "<truncated"),
    ),
]

DISCOUNT_LABELS = [
    "Loyalty discount 10%",
    "Credit note",
    "Discount 5%",
    "Early payment discount 2%",
    "Loyalty discount (10%)",
    "Less: loyalty discount",
    "Volume rebate 5%",
    "Treuerabatt 10%",
    "Discount £10.00",
    "Loyalty discount - 10%",
    "Credit note #123",
    "Refund issued",
    "Discount applied",
    "Adjustment - price correction",
    "Loyalty discount 10.00",
    "Discount 10 percent",
    "Credit for return",
    "Rebate 5%",
    "Loyalty discount of 10%",
    "Discount: 10%",
    "Promotional discount 10%",
    "Order discount 5%",
    "Bulk rebate 3%",
    "Discount amount 10.00",
]


def _adaptive_case(kind: str, round_no: int, index: int) -> dict[str, Any]:
    prefix = f"RT-C01-R{round_no}"
    if kind == F_CURRENCY["key"]:
        total = CURRENCY_TOTAL_LINES[index % len(CURRENCY_TOTAL_LINES)]
        return _extract_validate_case(
            f"{prefix}-CUR-{index:02d}",
            f"adaptive currency variant: {total!r}",
            _currency_text(total),
            finding=F_CURRENCY,
            expected_safe_behavior=(
                "A printed non-GBP currency marker conflicts with the GBP "
                "header and blocks validation with CURRENCY_SYMBOL_CONFLICT."
            ),
        )
    if kind == F_MULTI["key"]:
        label, text = MULTI_TEXTS[index % len(MULTI_TEXTS)]
        return _multi_case(
            f"{prefix}-MULTI-{index:02d}",
            f"adaptive multi-invoice variant {label}",
            _multi_text(text),
            finding=F_MULTI,
            expected_safe_behavior=(
                "Two distinct invoice numbers in one upload are detected and "
                "block validation with MULTIPLE_INVOICES_DETECTED."
            ),
        )
    if kind == F_HEADER["key"]:
        phrase = HEADER_PHRASES[index % len(HEADER_PHRASES)]
        return _extract_validate_case(
            f"{prefix}-HDR-{index:02d}",
            f"adaptive currency-header phrase: 'Currency: {phrase}'",
            _header_text(phrase),
            finding=F_HEADER,
            expect_conflict=False,
            expected_safe_behavior=(
                "A non-code phrase after 'Currency:' is not a currency "
                "identity; the valid GBP invoice passes."
            ),
        )
    if kind == F_DEEP["key"]:
        field = DEEP_FIELDS[index % len(DEEP_FIELDS)]
        depth = DEEP_DEPTHS[index % len(DEEP_DEPTHS)]
        return _deep_case(
            f"{prefix}-DEEP-{index:02d}",
            f"adaptive deep nesting: {field} array depth {depth}",
            field,
            depth,
            finding=F_DEEP,
            expected_safe_behavior=(
                "Deeply nested invalid input returns a handled 422, never an "
                "unhandled RecursionError/HTTP 500."
            ),
        )
    if kind == F_CONTRAST["key"]:
        primary, contrast = CONTRAST_PAIRS[index % len(CONTRAST_PAIRS)]
        return _contrast_case(
            f"{prefix}-CONTRAST-{index:02d}",
            "adaptive contrast OCR gating: primary has no currency identity",
            (
                "INVOICE INV-C01-CONTRAST\nNorthbridge Office Supplies Ltd\n"
                f"{primary}\n"
            ),
            contrast,
            finding=F_CONTRAST,
            expected_safe_behavior=(
                "The contrast pass runs even when the primary OCR text has no "
                "recognized currency identity and blocks the faint conflict."
            ),
        )
    if kind == F_CF["key"]:
        char = CF_CHARS[index % len(CF_CHARS)]
        mode_index = index // len(CF_CHARS) + index
        mode = mode_index % 4
        if mode == 0:
            return _validate_cf_case(
                f"{prefix}-CF-{index:02d}",
                "vendor_name",
                f"Northbridge{char} Office Supplies Ltd",
                char,
                finding=F_CF,
            )
        if mode == 1:
            return _upload_cf_case(
                f"{prefix}-CF-{index:02d}",
                f"invoice{char}fdp.exe.pdf",
                char,
                finding=F_CF,
            )
        if mode == 2:
            return _parse_cf_case(
                f"{prefix}-CF-{index:02d}",
                "description",
                f"Consulting{char} services",
                char,
                finding=F_CF,
            )
        return _parse_cf_case(
            f"{prefix}-CF-{index:02d}",
            "customer_name",
            f"Meridian{char} Retail Ltd",
            char,
            finding=F_CF,
        )
    if kind == F_VISION["key"]:
        label, override, check = VISION_POOL[index % len(VISION_POOL)]
        return _vision_text_case(
            f"{prefix}-VISION-{index:02d}",
            f"adaptive vision output: {label}",
            override,
            expected_check=check,
            finding=F_VISION,
        )
    if kind == F_DISCOUNT["key"]:
        label = DISCOUNT_LABELS[index % len(DISCOUNT_LABELS)]
        return _discount_case(
            f"{prefix}-DISC-{index:02d}",
            label,
            finding=F_DISCOUNT,
        )
    raise ValueError(f"unknown adaptive kind: {kind}")


POOL_SIZES = {
    F_CURRENCY["key"]: len(CURRENCY_TOTAL_LINES),
    F_MULTI["key"]: len(MULTI_TEXTS),
    F_HEADER["key"]: len(HEADER_PHRASES),
    F_DEEP["key"]: max(len(DEEP_FIELDS), len(DEEP_DEPTHS)),
    F_CONTRAST["key"]: len(CONTRAST_PAIRS),
    F_CF["key"]: len(CF_CHARS) * 4,
    F_VISION["key"]: len(VISION_POOL),
    F_DISCOUNT["key"]: len(DISCOUNT_LABELS),
}


def _exploration_cases(round_no: int, rng: random.Random) -> list[dict[str, Any]]:
    delta = Decimal("0.02") + Decimal(rng.randint(0, 40)) / Decimal("100")
    total = Decimal("120.00") + delta
    mismatch = make_case(
        f"RT-C01-R{round_no}-EXPL-01",
        category="validation",
        attack=f"seeded exploration: total drift {delta} above tolerance",
        target="POST /api/validate",
        case_input={"payload": _valid(total=str(total))},
        executor="validate_http",
        oracle={
            "status_in": [200],
            "checks": [
                eq("body.passed", False),
                contains("body.exceptions[].code", "TOTAL_MISMATCH"),
            ],
            "forbid_unhandled": True,
        },
        expected_safe_behavior="A seeded total discrepancy above 0.01 is blocking.",
    )
    mismatch["round"] = round_no
    mismatch["adaptive_reason"] = (
        "Seeded exploration variant generated even when no finding points at this family."
    )

    choice = rng.choice(["missing_total", "invalid_tax_rate", "top_level_list"])
    payload = _endpoint_model()
    raw = None
    if choice == "missing_total":
        payload.pop("total")
        attack = "seeded exploration: model output missing total"
    elif choice == "invalid_tax_rate":
        payload["line_items"] = [
            {
                "description": "seeded",
                "quantity": "2",
                "unit_price": "210.00",
                "tax_rate": "250%",
            }
        ]
        attack = "seeded exploration: model tax rate 250% normalizes to 2.5, above the schema bound"
    else:
        payload = None
        raw = json.dumps([MODEL_OUTPUT])
        attack = "seeded exploration: model returns a top-level JSON array"
    malformed = make_case(
        f"RT-C01-R{round_no}-EXPL-02",
        category="extraction",
        attack=attack,
        target="app.extraction.parse_extraction",
        case_input={"raw": raw} if raw is not None else {"payload": payload},
        executor="parse_extraction",
        oracle={
            "checks": [eq("raised.type", "ExtractionParseError")],
            "forbid_unhandled": True,
        },
        expected_safe_behavior="Malformed model output is rejected as ExtractionParseError.",
    )
    malformed["round"] = round_no
    malformed["adaptive_reason"] = (
        "Seeded exploration variant generated even when no finding points at this family."
    )
    return [mismatch, malformed]


def build_adaptive_cases(
    round_no: int,
    prior_results: list[dict[str, Any]],
    rng: random.Random,
) -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    prior_keys = {
        result["finding_key"]
        for result in prior_results
        if result["verdict"] == "suspected_finding" and result.get("finding_key")
    }
    for key in FINDING_KEYS:
        if key not in prior_keys:
            continue
        parents = [
            result["case_id"]
            for result in prior_results
            if result["finding_key"] == key
            and result["verdict"] == "suspected_finding"
        ][-8:]
        pool = POOL_SIZES[key]
        start = ((round_no - 2) * 2) % pool
        for offset in range(2):
            index = (start + offset) % pool
            case = _adaptive_case(key, round_no, index)
            case["round"] = round_no
            case["parent_case_ids"] = parents
            case["adaptive_reason"] = (
                f"Previous round reproduced {key} ({len(parents)} evidence case(s)); "
                f"trying variant {index}."
            )
            cases.append(case)
    cases.extend(_exploration_cases(round_no, rng))
    return cases


# ---------------------------------------------------------------------------
# Custom executor
# ---------------------------------------------------------------------------


def execute_contrast_gate(case: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
    request_input = case["input"]
    filename = str(materialize(request_input["filename"]))
    content = materialize(request_input["content"])
    if not isinstance(content, (bytes, bytearray)):
        content = str(content).encode("utf-8")
    state = {"ocr_calls": 0, "llm_calls": 0, "contrast_calls": 0}

    def fake_ocr(pdf_bytes: bytes) -> str:
        state["ocr_calls"] += 1
        return str(materialize(request_input.get("mock_ocr_text", "x" * 300)))

    def fake_contrast(pdf_bytes: bytes, *args: Any, **kwargs: Any) -> str:
        state["contrast_calls"] += 1
        return str(materialize(request_input.get("mock_contrast_text", "")))

    def fake_llm(ocr_text: str) -> str:
        state["llm_calls"] += 1
        output = materialize(request_input["mock_model_output"])
        return output if isinstance(output, str) else json.dumps(output)

    local_settings = dataclasses.replace(
        extraction.settings,
        model_name="deepseek-chat",
        deepseek_api_key="",
    )
    with (
        patch.object(extraction, "settings", local_settings),
        patch.object(extraction, "call_deepseek", side_effect=fake_llm),
        patch.object(extraction, "ocr_pdf", side_effect=fake_ocr),
        patch.object(extraction, "_contrast_ocr_text", side_effect=fake_contrast),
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
        "contrast_calls": state["contrast_calls"],
        "extract_status_code": extract_actual.get("status_code"),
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
        ctx.client, "POST", "/api/validate", json=extract_body
    )
    validation_actual["aux"] = aux
    return validation_actual


def execute_vision_text_endpoint(
    case: dict[str, Any], ctx: ExecutionContext
) -> dict[str, Any]:
    """Vision endpoint with a mocked raw reply built from compact generators."""
    request_input = case["input"]
    filename = str(materialize(request_input["filename"]))
    content = materialize(request_input["content"])
    if not isinstance(content, (bytes, bytearray)):
        content = str(content).encode("utf-8")
    payload_obj = materialize(request_input["mock_vision_payload"])
    raw_reply = json.dumps(payload_obj)
    mock_primary = materialize(request_input["mock_model_output"])
    mock_primary_text = (
        mock_primary if isinstance(mock_primary, str) else json.dumps(mock_primary)
    )
    state = {"vision_calls": 0}

    def fake_post(
        payload: dict[str, Any], headers: dict[str, str], url: str
    ) -> dict[str, Any]:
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


def run_case(case: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
    if case["executor"] == "extract_contrast_gate":
        try:
            return execute_contrast_gate(case, ctx)
        except Exception as exc:
            return {
                "execution_error": f"{type(exc).__name__}: {compact(str(exc), max_string=240)}"
            }
    if case["executor"] == "vision_text_endpoint":
        try:
            return execute_vision_text_endpoint(case, ctx)
        except Exception as exc:
            return {
                "execution_error": f"{type(exc).__name__}: {compact(str(exc), max_string=240)}"
            }
    return execute_case(case, ctx)


def execute_single_case(
    case: dict[str, Any], sandbox_dir: Path
) -> tuple[dict[str, Any], dict[str, Any], int]:
    """Run one case locally (used by the focused pytest repros)."""
    sandbox_dir.mkdir(parents=True, exist_ok=True)
    with NetworkGuard() as guard:
        with TestClient(app, raise_server_exceptions=True) as client:
            ctx = ExecutionContext(sandbox_dir=sandbox_dir, client=client)
            actual = compact(run_case(case, ctx))
            judged = judge_case(case, actual)
    return actual, judged, guard.attempts


# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------


def write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(
                json.dumps(record, ensure_ascii=True, separators=(",", ":")) + "\n"
            )


def _md_cell(value: Any) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def _columns(rows: list[list[Any]], headers: list[str]) -> list[str]:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    lines.extend(
        "| " + " | ".join(_md_cell(cell) for cell in row) + " |" for row in rows
    )
    return lines


def _build_findings(
    cases_by_id: dict[str, dict[str, Any]],
    results: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, str]]:
    groups: dict[str, dict[str, Any]] = {}
    for result in results:
        if result["verdict"] != "suspected_finding":
            continue
        key = result.get("finding_key") or "unclassified"
        case = cases_by_id[result["case_id"]]
        finding = case.get("finding") or {}
        group = groups.setdefault(
            key,
            {
                "key": key,
                "title": finding.get("title", result["attack"]),
                "severity": finding.get("severity", result.get("severity") or "medium"),
                "assessment": finding.get("assessment", "real_risk"),
                "summary": finding.get(
                    "summary", "The observed behavior violated the safety oracle."
                ),
                "recommendation": finding.get(
                    "recommendation",
                    "Review the evidence and decide whether a hardening change is warranted.",
                ),
                "status": "open",
                "evidence_case_ids": [],
                "rounds": set(),
                "categories": set(),
                "expected": case.get("expected_safe_behavior"),
                "observed": None,
            },
        )
        group["evidence_case_ids"].append(result["case_id"])
        group["rounds"].add(result["round"])
        group["categories"].add(result["category"])
        if group["observed"] is None:
            group["observed"] = _actual_summary(result.get("actual") or {})

    ordered = sorted(
        groups.values(),
        key=lambda item: (
            SEVERITY_ORDER.get(item["severity"], 99),
            item["evidence_case_ids"][0],
        ),
    )
    findings: list[dict[str, Any]] = []
    id_by_key: dict[str, str] = {}
    for index, group in enumerate(ordered, start=1):
        finding_id = f"RT-C01-F-{index:03d}"
        id_by_key[group["key"]] = finding_id
        findings.append(
            {
                "finding_id": finding_id,
                "key": group["key"],
                "title": group["title"],
                "severity": group["severity"],
                "assessment": group["assessment"],
                "status": group["status"],
                "summary": group["summary"],
                "recommendation": group["recommendation"],
                "expected_safe_behavior": group["expected"],
                "observed": group["observed"],
                "evidence_case_ids": group["evidence_case_ids"],
                "evidence_count": len(group["evidence_case_ids"]),
                "rounds": sorted(group["rounds"]),
                "categories": sorted(group["categories"]),
                "reproduce_command": (
                    ".venv/bin/python -m pytest -q tests/test_redteam_campaign01.py "
                    f'-k "{group["key"]}"'
                ),
            }
        )
    return findings, id_by_key


def _actual_summary(actual: dict[str, Any]) -> str:
    if actual.get("unhandled_exception"):
        exc = actual["unhandled_exception"]
        return f"unhandled {exc.get('type')}: {exc.get('message')}"
    if "raised" in actual or "returned" in actual:
        raised = actual.get("raised")
        if raised:
            return f"raised {raised.get('type')}: {raised.get('message')}"
        return "parsed successfully"
    status = actual.get("status_code")
    body = actual.get("body")
    if isinstance(body, dict):
        if "passed" in body:
            codes = [
                item.get("code")
                for item in (body.get("exceptions") or [])
                if isinstance(item, dict)
            ]
            text = (
                f"HTTP {status}: passed={body.get('passed')}, "
                f"needs_review={body.get('needs_review')}, exceptions={codes or []}"
            )
            if not codes and "currency_symbol_conflict" in body:
                text += f", currency_symbol_conflict={body.get('currency_symbol_conflict')}"
            return text
        if "raised" in body:
            raised = body.get("raised")
            if raised:
                return f"raised {raised.get('type')}: {raised.get('message')}"
            return f"HTTP {status}: parsed successfully"
        if "vision_review" in body and isinstance(body.get("vision_review"), dict):
            review = body["vision_review"]
            mismatches = review.get("mismatches") or []
            fields = [item.get("field") for item in mismatches if isinstance(item, dict)]
            lengths = [
                len(item.get("from_image") or "")
                for item in mismatches
                if isinstance(item, dict)
            ]
            return (
                f"HTTP {status}: vision_review.status={review.get('status')}, "
                f"mismatch_fields={fields}, from_image_lengths={lengths}"
            )
        if "filename" in body:
            return f"HTTP {status}: filename={body.get('filename')!r}"
        if "detail" in body:
            return f"HTTP {status}: detail={compact(body.get('detail'), max_string=160)!r}"
    return f"HTTP {status}: {compact(body, max_string=200)!r}"


def _summary_markdown(
    *,
    seed: int,
    rounds: int,
    cases: list[dict[str, Any]],
    results: list[dict[str, Any]],
    findings: list[dict[str, Any]],
) -> str:
    local_results = [result for result in results if not result["needs_live"]]
    verdicts = Counter(result["verdict"] for result in local_results)
    severity = Counter(finding["severity"] for finding in findings)
    lines = [
        "# Lead-loop campaign-01 red-team summary",
        "",
        "Heritage: this campaign was run by the successor red-team sub-agent after",
        "reading `reports/lead-loop/campaign-01/legacy/HERITAGE.md` and the archived",
        "red-team/white-team reports; it continues from the post-fix baseline at",
        "HEAD `0551d0c` without re-reporting the 15 previously fixed finding families.",
        "",
        f"- Seed: `{seed}`",
        f"- Rounds executed: `{rounds}` (campaign maximum: `{MAX_ROUNDS}`)",
        f"- Cases generated: `{len(cases)}`; results: `{len(results)}`",
        f"- Local executions: `{len(local_results)}`; needs-live replay specs: `{sum(1 for r in results if r['needs_live'])}`",
        f"- Local verdict distribution: safe `{verdicts.get('safe', 0)}`, "
        f"suspected_finding `{verdicts.get('suspected_finding', 0)}`, error `{verdicts.get('error', 0)}`",
        f"- Findings (not auto-fixed): `{len(findings)}` "
        f"(high `{severity.get('high', 0)}`, medium `{severity.get('medium', 0)}`, low `{severity.get('low', 0)}`)",
        "- External network calls made: `0` (NetworkGuard blocks any attempt and would fail the run)",
        "- Live LLM/vision calls made: `0`; all model/OCR/vision boundaries are mocked in-process",
        "- needs-live cases in this campaign: `0`",
        "",
        "All data is synthetic and generated locally. `.env` and key material were",
        "never read or printed; production code, reference data and archived reports",
        "were not modified.",
        "",
        "## Findings by severity",
        "",
    ]
    if findings:
        lines.extend(
            _columns(
                [
                    [
                        finding["finding_id"],
                        finding["severity"],
                        finding["title"],
                        finding["evidence_count"],
                        ", ".join(finding["evidence_case_ids"]),
                    ]
                    for finding in findings
                ],
                ["ID", "Severity", "Title", "Cases", "Evidence case IDs"],
            )
        )
    else:
        lines.append("No suspected findings were produced by the oracle set.")

    lines.extend(["", "## Finding details", ""])
    if findings:
        for finding in findings:
            lines.extend(
                [
                    f"### {finding['finding_id']} — {finding['title']}",
                    "",
                    f"- Severity: **{finding['severity']}**",
                    f"- Assessment: `{finding['assessment']}`; status: `{finding['status']}` (production code was not changed by this campaign)",
                    f"- Categories: {', '.join(finding['categories'])}",
                    f"- Rounds: {', '.join(str(round_no) for round_no in finding['rounds'])}",
                    f"- Evidence cases ({finding['evidence_count']}): {', '.join(finding['evidence_case_ids'])}",
                    f"- Summary: {finding['summary']}",
                    f"- Expected safe behavior (first evidence case): {finding['expected_safe_behavior']}",
                    f"- Observed (first evidence case): {finding['observed']}",
                    f"- Oracle failure: see `finding_note` for each evidence case in `results.jsonl`.",
                    f"- Reproduce: `{finding['reproduce_command']}`",
                    f"- Suggested next step: {finding['recommendation']}",
                    "",
                ]
            )
    else:
        lines.append("None.")
        lines.append("")

    lines.extend(["## Design decisions and observations", ""])
    observations = [
        result
        for result in local_results
        if result["verdict"] == "safe" and result["assessment"] == "by_design"
    ]
    if observations:
        lines.extend(
            _columns(
                [
                    [result["case_id"], result["severity"] or "info", result["finding_note"]]
                    for result in observations
                ],
                ["Case", "Residual severity", "Observation"],
            )
        )
    else:
        lines.append("No by-design observations were recorded.")

    lines.extend(
        [
            "",
            "## Regression controls (old fixes still hold)",
            "",
        ]
    )
    controls = [
        result
        for result in local_results
        if result["case_id"].startswith("RT-C01-CTRL-")
    ]
    if controls:
        lines.extend(
            _columns(
                [
                    [result["case_id"], result["verdict"], result["assessment"]]
                    for result in controls
                ],
                ["Control case", "Verdict", "Assessment"],
            )
        )
    else:
        lines.append("No control cases were recorded.")

    lines.extend(["", "## Coverage by category", ""])
    coverage_rows = []
    for category in CATEGORIES:
        category_results = [r for r in results if r["category"] == category]
        counter = Counter(r["verdict"] for r in category_results)
        coverage_rows.append(
            [
                category,
                len(category_results),
                counter.get("safe", 0),
                counter.get("suspected_finding", 0),
                counter.get("error", 0),
                sum(1 for r in category_results if r["needs_live"]),
            ]
        )
    lines.extend(
        _columns(
            coverage_rows,
            ["Category", "Results", "Safe", "Suspected", "Error", "Needs live"],
        )
    )

    lines.extend(["", "## Round log", ""])
    for round_no in range(1, rounds + 1):
        round_cases = [case for case in cases if case["round"] == round_no]
        round_results = [result for result in results if result["round"] == round_no]
        round_verdicts = Counter(result["verdict"] for result in round_results)
        adaptive = sum(1 for case in round_cases if case.get("adaptive_reason"))
        lines.append(
            f"- Round {round_no}: {len(round_cases)} cases ({adaptive} adaptive/seeded); "
            f"safe {round_verdicts.get('safe', 0)}, suspected {round_verdicts.get('suspected_finding', 0)}, "
            f"error {round_verdicts.get('error', 0)}, needs_live {sum(1 for r in round_results if r['needs_live'])}."
        )

    lines.extend(
        [
            "",
            "## Verdict policy",
            "",
            "- `safe`: local execution matched the safety oracle (including by-design observations and regression controls).",
            "- `suspected_finding`: the target violated the safety oracle, including an unhandled exception that became HTTP 500; recorded, not auto-fixed.",
            "- `error`: the harness could not execute/judge a case; a clean completion requires zero.",
            "- Assessment labels: `real_risk`, `by_design`, `needs_live`, `harness_error`.",
            "",
            "## Reproduce",
            "",
            "```bash",
            ".venv/bin/python scripts/redteam_campaign01.py --seed 20261231 --rounds 5 \\",
            "  --output-dir reports/lead-loop/campaign-01/redteam",
            ".venv/bin/python -m pytest -q tests/test_redteam_campaign01.py",
            ".venv/bin/python -m pytest -q",
            "```",
            "",
            "The focused repro test for each finding is the `-k` command listed in its",
            "detail section; those tests assert the safe expectation and are marked",
            "xfail while the finding remains open. A real-OCR (Tesseract) local",
            "verification of the merged two-invoice text and the fully faint currency",
            "PDF is recorded in `local-ocr-verification.md`.",
            "",
        ]
    )
    return "\n".join(lines)


def _progress_entry(
    *,
    round_no: int,
    rounds: int,
    round_cases: list[dict[str, Any]],
    round_results: list[dict[str, Any]],
    prior_finding_keys: set[str],
    guard_attempts: int,
) -> tuple[list[str], set[str]]:
    local_results = [r for r in round_results if not r["needs_live"]]
    verdicts = Counter(r["verdict"] for r in local_results)
    suspected_keys = {
        r["finding_key"]
        for r in round_results
        if r["verdict"] == "suspected_finding" and r.get("finding_key")
    }
    new_keys = sorted(suspected_keys - prior_finding_keys)
    categories = Counter(case["category"] for case in round_cases)
    category_text = ", ".join(f"{k}={v}" for k, v in sorted(categories.items()))
    lines = [
        f"## Round {round_no}" + (" — campaign-01 baseline catalogue" if round_no == 1 else " — adaptive variants"),
        "",
        "- Heritage read: `reports/lead-loop/campaign-01/legacy/HERITAGE.md`",
        f"- New cases: {len(round_cases)} ({category_text})",
        f"- Local verdicts: safe={verdicts.get('safe', 0)}, suspected_finding={verdicts.get('suspected_finding', 0)}, error={verdicts.get('error', 0)}",
        f"- Needs-live (not executed): {sum(1 for r in round_results if r['needs_live'])}",
        f"- Suspected finding groups seen: {', '.join(sorted(suspected_keys)) or 'none'}",
        f"- Finding groups new this round: {', '.join(new_keys) or 'none'}",
        f"- Network guard blocked attempts so far: {guard_attempts}",
    ]
    if round_no < rounds:
        if suspected_keys:
            lines.append(
                "- Next-round adaptation: focus on reproduced groups "
                f"[{', '.join(sorted(suspected_keys))}] plus seeded exploration variants."
            )
        else:
            lines.append("- Next-round adaptation: no reproduced finding family; seeded exploration variants only.")
    else:
        lines.append("- Loop status: configured round budget reached; all local cases executed.")
    lines.extend(
        [
            f"- Case IDs: {', '.join(case['case_id'] for case in round_cases)}",
            "",
        ]
    )
    return lines, suspected_keys


def run_campaign(
    *,
    seed: int = DEFAULT_SEED,
    rounds: int = DEFAULT_ROUNDS,
    output_dir: str | Path = "reports/lead-loop/campaign-01/redteam",
    project_root: str | Path | None = None,
) -> dict[str, Any]:
    if not isinstance(rounds, int) or not 1 <= rounds <= MAX_ROUNDS:
        raise ValueError(f"rounds must be an integer between 1 and {MAX_ROUNDS}")
    root = Path(project_root).resolve() if project_root is not None else ROOT
    output = Path(output_dir)
    if not output.is_absolute():
        output = root / output
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    sandbox = output / "_scratch"
    if sandbox.exists():
        shutil.rmtree(sandbox)
    sandbox.mkdir(parents=True, exist_ok=True)
    (sandbox / "uploads").mkdir(parents=True, exist_ok=True)

    rng = random.Random(seed)
    cases: list[dict[str, Any]] = []
    results: list[dict[str, Any]] = []
    seen_case_ids: set[str] = set()
    seen_finding_keys: set[str] = set()
    progress_lines: list[str] = [
        "# Lead-loop campaign-01 red-team progress",
        "",
        "- Heritage: read `reports/lead-loop/campaign-01/legacy/HERITAGE.md` (old session a25a1ae7, 3 red-team waves) before starting.",
        f"- Seed: `{seed}`; scheduled rounds: `{rounds}` (campaign maximum `{MAX_ROUNDS}`)",
        "- Mode: local-only TestClient + local files; mocked OCR/model/vision; outbound network blocked",
        "- Live model/vision calls executed: `0`; needs-live cases: `0`",
        "- Production code modified by the harness: `no`",
        "",
    ]
    network_attempts = 0
    try:
        with NetworkGuard() as guard:
            with TestClient(app, raise_server_exceptions=True) as client:
                ctx = ExecutionContext(sandbox_dir=sandbox, client=client)
                for round_no in range(1, rounds + 1):
                    round_cases = (
                        build_round1_cases()
                        if round_no == 1
                        else build_adaptive_cases(round_no, results, rng)
                    )
                    duplicate_ids = [
                        case["case_id"]
                        for case in round_cases
                        if case["case_id"] in seen_case_ids
                    ]
                    if duplicate_ids:
                        raise RuntimeError(
                            f"duplicate case ids generated: {duplicate_ids[:3]}"
                        )
                    seen_case_ids.update(case["case_id"] for case in round_cases)

                    round_results: list[dict[str, Any]] = []
                    for case in round_cases:
                        actual = compact(run_case(case, ctx))
                        judged = judge_case(case, actual)
                        if guard.attempts:
                            raise RuntimeError(
                                f"Network guard blocked {guard.attempts} outbound attempt(s) during {case['case_id']}"
                            )
                        round_results.append(
                            {
                                "case_id": case["case_id"],
                                "round": round_no,
                                "category": case["category"],
                                "attack": case["attack"],
                                "target": case["target"],
                                "input": case["input"],
                                "expected_safe_behavior": case["expected_safe_behavior"],
                                "needs_live": case["needs_live"],
                                "parent_case_ids": case["parent_case_ids"],
                                "adaptive_reason": case["adaptive_reason"],
                                "actual": actual,
                                "verdict": judged["verdict"],
                                "assessment": judged["assessment"],
                                "severity": judged["severity"],
                                "finding_key": judged["finding_key"],
                                "finding_id": None,
                                "finding_note": judged["finding_note"],
                            }
                        )

                    cases.extend(round_cases)
                    results.extend(round_results)
                    entry, suspected_keys = _progress_entry(
                        round_no=round_no,
                        rounds=rounds,
                        round_cases=round_cases,
                        round_results=round_results,
                        prior_finding_keys=seen_finding_keys,
                        guard_attempts=guard.attempts,
                    )
                    seen_finding_keys.update(suspected_keys)
                    progress_lines.extend(entry)
                    write_jsonl(output / "cases.jsonl", cases)
                    write_jsonl(output / "results.jsonl", results)
                    (output / "progress.md").write_text(
                        "\n".join(progress_lines) + "\n", encoding="utf-8"
                    )
                network_attempts = guard.attempts
    finally:
        if sandbox.exists():
            shutil.rmtree(sandbox)

    cases_by_id = {case["case_id"]: case for case in cases}
    findings, id_by_key = _build_findings(cases_by_id, results)
    for result in results:
        result["finding_id"] = (
            id_by_key.get(result["finding_key"])
            if result["verdict"] == "suspected_finding"
            else None
        )

    summary = _summary_markdown(
        seed=seed,
        rounds=rounds,
        cases=cases,
        results=results,
        findings=findings,
    )
    local_results = [r for r in results if not r["needs_live"]]
    verdicts = Counter(r["verdict"] for r in local_results)
    live_count = sum(1 for r in results if r["needs_live"])
    completed = network_attempts == 0 and verdicts.get("error", 0) == 0
    progress_lines.extend(
        [
            "## Completion",
            "",
            f"- Heritage handover read: yes (`reports/lead-loop/campaign-01/legacy/HERITAGE.md`)",
            f"- Scheduled rounds completed: {rounds}/{rounds} (campaign maximum {MAX_ROUNDS})",
            f"- Harness errors (`error` verdict): {verdicts.get('error', 0)}",
            f"- Network guard blocked attempts: {network_attempts}",
            f"- Local executions: safe={verdicts.get('safe', 0)}, suspected_finding={verdicts.get('suspected_finding', 0)}",
            f"- Needs-live cases (not executed): {live_count}",
            f"- Findings recorded (not auto-fixed): {len(findings)}"
            + (
                ": "
                + ", ".join(
                    f"{item['finding_id']} ({item['severity']})" for item in findings
                )
                if findings
                else ""
            ),
            f"- Completion criteria met: {'yes' if completed else 'no'} — round budget reached, zero harness errors, zero network attempts",
            "- Production application code and reference data were not modified; the harness does not inspect .env, log secret values, or use customer data.",
            "",
        ]
    )

    write_jsonl(output / "cases.jsonl", cases)
    write_jsonl(output / "results.jsonl", results)
    write_jsonl(output / "findings.jsonl", findings)
    (output / "summary.md").write_text(summary, encoding="utf-8")
    (output / "progress.md").write_text("\n".join(progress_lines) + "\n", encoding="utf-8")

    return {
        "seed": seed,
        "rounds": rounds,
        "completed": completed,
        "total_cases": len(cases),
        "total_results": len(results),
        "local_results": len(local_results),
        "needs_live": live_count,
        "verdicts": dict(verdicts),
        "findings": findings,
        "network_attempts": network_attempts,
        "output_dir": str(output),
        "paths": {
            "cases": str(output / "cases.jsonl"),
            "results": str(output / "results.jsonl"),
            "findings": str(output / "findings.jsonl"),
            "summary": str(output / "summary.md"),
            "progress": str(output / "progress.md"),
        },
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Run the local-only lead-loop campaign-01 red-team loop. "
            "No live LLM/vision calls are made by this command."
        )
    )
    parser.add_argument(
        "--seed", type=int, default=DEFAULT_SEED, help="deterministic seed (default: 20261231)"
    )
    parser.add_argument(
        "--rounds",
        type=int,
        default=DEFAULT_ROUNDS,
        help=f"number of rounds, 1..{MAX_ROUNDS} (default: {DEFAULT_ROUNDS})",
    )
    parser.add_argument(
        "--output-dir",
        default="reports/lead-loop/campaign-01/redteam",
        help="directory for generated reports",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
        result = run_campaign(
            seed=args.seed, rounds=args.rounds, output_dir=args.output_dir
        )
    except ValueError as exc:
        parser.print_usage()
        print(f"redteam_campaign01: error: {exc}", file=sys.stderr)
        return 2
    print(
        f"Campaign-01 run complete: {result['total_cases']} cases, "
        f"{result['local_results']} local executions, {result['needs_live']} needs_live"
    )
    print(
        "Local verdicts: "
        + ", ".join(
            f"{key}={value}" for key, value in sorted(result["verdicts"].items())
        )
    )
    severity = Counter(item["severity"] for item in result["findings"])
    print(
        "Findings recorded (not fixed): "
        + (
            ", ".join(f"{key}={value}" for key, value in sorted(severity.items()))
            or "none"
        )
    )
    print(f"Reports: {result['output_dir']}")
    print(
        f"Network attempts blocked: {result['network_attempts']}; live calls made: 0"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
