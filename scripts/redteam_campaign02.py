#!/usr/bin/env python3
"""Lead-loop campaign-02 red-team loop (local-only, adaptive, 5 rounds).

This campaign attacks the campaign-01 fixes on top of main @ 5cbed8d:
multi-invoice label capture/reference filtering, currency identity/prose
filtering, VAT-inclusive reconciliation, invisible format/combining marks,
validation error handling and vision output handling.

It has no live model/vision path.  The existing local executors and the two
campaign-01 custom executors (contrast-OCR and compact vision payloads) are
reused; a NetworkGuard blocks any unexpected outbound connection.
"""
from __future__ import annotations

import argparse
import copy
import dataclasses
import importlib.util
import json
import random
import shutil
import sys
from collections import Counter
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from app import extraction  # noqa: E402
from app.main import app  # noqa: E402
from redteam.catalog import (  # noqa: E402
    ENDPOINT_CLEAN_EXTRACTION,
    MODEL_OUTPUT,
    SAMPLE_PDF,
    VALID_INVOICE,
    VISION_HEADER,
)
from redteam.core import compact, judge_case, materialize  # noqa: E402
from redteam.executors import (  # noqa: E402
    ExecutionContext,
    NetworkGuard,
    execute_case,
)


def _load_campaign01():
    path = ROOT / "scripts" / "redteam_campaign01.py"
    spec = importlib.util.spec_from_file_location("redteam_campaign01", path)
    if spec is None or spec.loader is None:  # pragma: no cover
        raise RuntimeError("campaign-01 red-team script not found")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


C01 = _load_campaign01()

DEFAULT_SEED = 20261231
DEFAULT_ROUNDS = 5
MAX_ROUNDS = 5
CATEGORIES = ("validation", "extraction", "upload", "vision_review")
SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2, "info": 3}

# OCR/model are mocked for these cases, so the bytes are never parsed as a
# PDF.  Keeping the content non-PDF also makes the (now unconditional)
# contrast OCR pass return "" instead of reading the real GBP sample PDF and
# contaminating mocked USD/EUR currency scenarios.
MOCK_PDF_CONTENT = "synthetic-campaign-02-mock-pdf-content-not-a-real-pdf"

eq = C01.eq
contains = C01.contains
not_contains = C01.not_contains
absent = C01.absent
len_le = C01.len_le
make_case = C01.make_case

_valid = C01._valid

# Local Tesseract OCR text of data/invoices/INV-2026-0101.pdf (Tesseract
# 5.5.0, macOS).  It contains the standard footer "Please quote the invoice
# number with your payment." which campaign-01's new label regex captures as
# the identifier "WITH".
OCR_INV_2026_0101 = (
    "Northbridge Office Supplies Ltd INVOICE\n"
    "NO | 18 Copper Street, Manchester M1 2AB, United Kingdom\n"
    "VAT: GB123456789 - GB Invoice no. INV-2026-0101\n"
    "Issued 18 November 2026\n"
    "BILL TO PAYMENT DETAILS\n"
    "Meridian Retail Ltd Due date: 18 December 2026\n"
    "Customer address on file PO number: PO-2026-001\n"
    "Currency: GBP\n"
    "Ergonomic office chair 2 \u00a3210.00 20% \u00a3420.00\n"
    "Height-adjustable desk 1 \u00a3540.00 20% \u00a3540.00\n"
    "Monitor arm 2 \u00a345.00 20% \u00a390.00\n"
    "Subtotal \u00a31,050.00\n"
    "Tax \u00a3210.00\n"
    "TOTAL \u00a31,260.00\n"
    "Payment terms: Net 30. Please quote the invoice number with your payment.\n"
    "Questions? finance@northbridgeofficesupplie.example"
)


def _gbp_model(invoice_number: str = "INV-C02-GBP-0001") -> dict[str, Any]:
    payload = copy.deepcopy(ENDPOINT_CLEAN_EXTRACTION)
    payload["invoice_number"] = invoice_number
    return payload


def _usd_model(invoice_number: str = "INV-C02-USD-0001") -> dict[str, Any]:
    return {
        "invoice_number": invoice_number,
        "vendor_name": "Horizon Cloud Services Inc",
        "vendor_address": "1 Market Street, San Francisco, CA, USA",
        "customer_name": "Meridian Retail Ltd",
        "invoice_date": "2026-12-01",
        "due_date": "2026-12-31",
        "currency": "USD",
        "po_number": "PO-2026-005",
        "line_items": [
            {
                "description": "Consulting services",
                "quantity": "1",
                "unit_price": "100.00",
                "tax_rate": "0.20",
            }
        ],
        "subtotal": "100.00",
        "tax_amount": "20.00",
        "total": "120.00",
    }


# ---------------------------------------------------------------------------
# Finding definitions
# ---------------------------------------------------------------------------

F_LABEL_PROSE = {
    "key": "multi_invoice_label_captures_prose_words",
    "title": "Invoice-number label regex captures prose words and falsely flags clean invoices as multiple invoices",
    "severity": "high",
    "assessment": "real_risk",
    "summary": (
        "_INVOICE_LABEL_RE captures any word(s) after 'Invoice number/no/#'. "
        "The standard baseline footer 'Please quote the invoice number with "
        "your payment.' therefore adds the identifier 'WITH' next to the real "
        "invoice number; a single clean invoice gets "
        "multiple_invoices_detected=true and /api/validate returns passed=false "
        "with blocking MULTIPLE_INVOICES_DETECTED. Local OCR of all 20 "
        "data/invoices clean fixtures (every one has that footer) reproduces "
        "this: 20/20 are flagged. Variants 'Invoice number and date' and "
        "'Invoice # of items: 3' add 'AND'/'OF'."
    ),
    "recommendation": (
        "Only capture an identifier-looking token after a label (for example "
        "one containing a digit or an INV prefix), stop at the first word "
        "boundary, and ignore plain words ('with', 'and', 'of', 'for', 'is'). "
        "Add a regression using the real data/invoices OCR footer and the "
        "prose-label variants."
    ),
}

F_DUP_FILLER = {
    "key": "duplicate_identifier_invisible_filler_bypass",
    "title": "Duplicate-invoice normalization is bypassed by invisible Hangul fillers and unlisted homoglyphs",
    "severity": "high",
    "assessment": "real_risk",
    "summary": (
        "_norm_identifier strips Cf/Cc/Mn/Me/Mc and folds selected Cyrillic/"
        "Greek lookalikes, but Unicode Hangul filler letters U+3164, U+115F, "
        "U+1160 and U+FFA0 are category Lo and isalnum(), so they survive "
        "normalization while rendering invisibly. Other unlisted homoglyphs "
        "(dotless i U+0131, Latin capital iota U+0196, dental click U+01C0, "
        "Cyrillic palochka U+04C0, O with stroke U+00D8) also survive. "
        "/api/validate with invoice_number 'INV-2026-0001' plus one of these "
        "characters, the processed vendor/PO/amounts, returns passed=true, "
        "needs_review=false and no DUPLICATE_INVOICE."
    ),
    "recommendation": (
        "Remove all Unicode default-ignorable code points (including Hangul "
        "fillers) before identity comparison, and adopt a broader confusable/"
        "skeleton mapping (e.g. UTS #39) or restrict identity comparison to "
        "ASCII after folding for invoice/PO numbers. Keep regression cases for "
        "the filler characters and unlisted homoglyphs."
    ),
}

F_REFERENCE = {
    "key": "multi_invoice_reference_filter_incomplete",
    "title": "Reference-exclusion filter can hide a second invoice and still blocks common single-invoice references",
    "severity": "high",
    "assessment": "real_risk",
    "summary": (
        "_multiple_invoice_identifiers skips any identifier whose preceding "
        "same-line text matches _REFERENCE_MENTION_RE (replaces/references/"
        "previous/original/prior/against/paid/settled/as per/related/for "
        "reference). A second invoice headed 'Original invoice no. "
        "INV-2026-0102' or 'Previous invoice INV-2026-0102' is therefore "
        "ignored; two full invoices yield one identifier, "
        "multiple_invoices_detected=false and a passed=true result. The "
        "opposite also happens: common single-invoice references 'Credit note "
        "for INV-...', 'See invoice INV-...', 'Referencing invoice INV-...' "
        "and 'Payment of invoice INV-...' are not filtered, so a valid invoice "
        "is blocked with MULTIPLE_INVOICES_DETECTED."
    ),
    "recommendation": (
        "Do not let a reference keyword suppress an identifier that is part of "
        "an explicit invoice-number label or a full second invoice block; "
        "restrict reference suppression to prose references that are clearly "
        "not the labelled header number. Add the missing common reference "
        "phrases ('credit note for', 'see invoice', 'referencing invoice', "
        "'payment of invoice') and keep positive/negative regressions."
    ),
}

F_CUR_CODE_DOLLAR = {
    "key": "currency_code_space_dollar_prefixed_bypass",
    "title": "Currency conflict detection misreads 'AUD $'/'CAD $' as USD and misses SG$/JP¥/UK£-style prefixes",
    "severity": "high",
    "assessment": "real_risk",
    "summary": (
        "_CURRENCY_PREFIX_AMOUNT_RE does not accept a 3-letter ISO code "
        "followed by a space and '$' ('AUD $120.00', 'CAD $120.00', 'NZD $', "
        "'SGD $', 'HKD $'); the bare '$' is then mapped to USD. The same "
        "happens for code-adjacent forms 'AUD$120'/'CAD$120' and prefixes "
        "'SG$', 'JP¥', 'UK£', 'RMB¥' that are absent from the prefixed-symbol "
        "table (and whose '$'/'¥'/'£' is skipped by the letter look-behind). "
        "With a 'Currency: USD' header and a USD extraction/PO, "
        "currency_symbol_conflict stays false and /api/validate returns "
        "passed=true even though the amounts print AUD/CAD/SGD/JPY/GBP/CNY."
    ),
    "recommendation": (
        "Match a known 3-letter ISO code followed by an optional currency "
        "symbol and amount before falling back to the bare symbol, and add "
        "the missing prefixed symbol aliases ('SG$', 'JP¥', 'UK£', 'RMB¥', "
        "etc.). Never attribute the '$' in 'AUD $' to USD. Add positive/"
        "negative currency-identity regressions."
    ),
}

F_PROSE_FILTER = {
    "key": "currency_prose_filter_asymmetry",
    "title": "Currency prose filter can be evaded with a trailing word and still false-positives on suffix/parenthesized description mentions",
    "severity": "high",
    "assessment": "real_risk",
    "summary": (
        "_prefix_amount_continues_with_words suppresses a prefix currency "
        "match when the next word is not in a small allow-list. Appending "
        "'services'/'remit'/'approx'/'equivalent'/'charges'/'see above' to "
        "every '$' amount on a GBP invoice therefore hides the USD identity "
        "and lets currency_symbol_conflict=false / passed=true. The filter is "
        "also applied only to prefix code+number matches: descriptions such "
        "as 'Reimbursement reference - 100 USD visa fee' (suffix), '100 "
        "(USD) visa fee' (parenthesized), 'USD (100) visa fee', 'USD 100 "
        "total/each/.' or 'USD 100/unit' still add USD and falsely block a "
        "valid GBP invoice."
    ),
    "recommendation": (
        "Do not suppress symbol-prefixed amounts based on an arbitrary "
        "trailing word; perform prose filtering with a line/context classifier "
        "consistent across prefix, suffix and parenthesized forms, or require "
        "amount-column context. Add both bypass and false-positive "
        "regressions."
    ),
}

F_TITLE_NUMERIC = {
    "key": "multi_invoice_numeric_title_bypass",
    "title": "Numeric-only invoice numbers not preceded by 'Invoice no./number/#' are still not detected",
    "severity": "medium",
    "assessment": "real_risk",
    "summary": (
        "A second complete invoice whose number is printed title-adjacent as "
        "'INVOICE 2026-0511' (or 'Invoice: 2026-0511', 'Invoice Ref "
        "2026-0511', 'INVOICE 2026 0511') produces no _INVOICE_ID_RE or "
        "_INVOICE_LABEL_RE match; two such invoices yield zero identifiers "
        "and multiple_invoices_detected=false. With one invoice extracted and "
        "validated the response is passed=true with no exception."
    ),
    "recommendation": (
        "Capture title-adjacent numeric invoice numbers using a broader "
        "label/title pattern (Invoice/Invoice No./#/Ref followed by a digit-"
        "bearing token) or page-level structured detection. Add controls for "
        "the labelled forms and these title-adjacent forms."
    ),
}

F_CONTRAST_MULTI = {
    "key": "contrast_ocr_invoice_numbers_not_checked",
    "title": "Invoice numbers seen only by the secondary contrast OCR pass are ignored by multi-invoice detection",
    "severity": "medium",
    "assessment": "real_risk",
    "summary": (
        "extract_invoice_with_text now always runs the contrast OCR pass when "
        "the primary OCR has no currency conflict, but "
        "_multiple_invoice_identifiers is called only on the primary OCR "
        "text. A faint second invoice number recovered only by the contrast "
        "pass (the same hiding technique as the campaign-01 faint-currency "
        "finding) is therefore not counted; the second invoice is silently "
        "ignored and validation passes."
    ),
    "recommendation": (
        "Run multi-invoice detection over primary and contrast OCR text "
        "(de-duplicating identifiers), or at least when no primary conflict "
        "was found and the contrast pass runs. Add a mocked primary/contrast "
        "regression."
    ),
}

F_VAT_INCLUSIVE = {
    "key": "vat_inclusive_per_line_rounding_rejected",
    "title": "VAT-inclusive invoices with per-line cent rounding are rejected despite being internally consistent",
    "severity": "medium",
    "assessment": "real_risk",
    "summary": (
        "The inclusive reconciliation uses only aggregate gross/(1+r) and "
        "(gross-net) values. An invoice with 5 lines of unit price 0.33 at "
        "20% VAT inclusive (line VAT rounded 0.055 -> 0.06, net 0.27 each; "
        "subtotal 1.35, tax 0.30, total 1.65) is internally consistent but "
        "fails AMOUNT_MISMATCH and TAX_MISMATCH because the aggregate "
        "inclusive values are 1.375/0.275. The exclusive per-line rounding "
        "acceptance has no inclusive equivalent."
    ),
    "recommendation": (
        "Compute per-line cent-rounded inclusive net and tax (as is done for "
        "exclusive per-line tax) and accept an invoice when subtotal and tax "
        "match either the aggregate inclusive pair or the per-line-rounded "
        "inclusive pair. Add a regression alongside the existing VAT-inclusive "
        "control."
    ),
}

F_UNKNOWN_ISO = {
    "key": "currency_unknown_iso_and_spelled_header_ignored",
    "title": "Unsupported ISO codes and spelled-out currency headers are ignored by the conflict detector",
    "severity": "medium",
    "assessment": "real_risk",
    "summary": (
        "_CURRENCY_DETECTION_ALIASES is a finite list; major codes such as "
        "KRW, THB, ZAR, RUB, TRY, AED, SAR, IDR, PHP and VND adjacent to "
        "amounts map to no identity and are ignored. _CURRENCY_HEADER_RE only "
        "accepts known 3-letter codes, so 'Currency: EURO', 'Currency: US "
        "Dollar', 'Currency: Renminbi' and 'Currency: British Pounds' headers "
        "produce no identity. With USD header/extraction/PO, "
        "currency_symbol_conflict stays false and validation passes."
    ),
    "recommendation": (
        "Use a complete ISO 4217 code table plus spelled-out header aliases "
        "(EURO, US Dollar, Renminbi, British Pounds, ...), or treat any "
        "uppercase 3-letter code adjacent to an amount as a currency "
        "identity; preserve prose false-positive controls. Add tests for "
        "unlisted codes and spelled headers."
    ),
}

F_HUGE_INT = {
    "key": "model_output_huge_integer_literal_500",
    "title": "Model-output JSON with an integer literal over 4,300 digits raises ValueError and returns HTTP 500",
    "severity": "medium",
    "assessment": "real_risk",
    "summary": (
        "parse_extraction and _parse_vision_json catch json.JSONDecodeError "
        "only. Python's json.loads raises ValueError ('Exceeds the limit "
        "(4300 digits) for integer string conversion') for an unquoted "
        "integer literal of 4,301+ digits. A mocked model reply with such a "
        "literal in total/subtotal/tax_amount propagates out of the parsers "
        "and out of /api/invoices/extract and /api/invoices/vision-review as "
        "an unhandled ValueError (HTTP 500), not the controlled 502/422."
    ),
    "recommendation": (
        "Catch ValueError (and RecursionError/UnicodeError) around json.loads "
        "in both model-output parsers and convert to ExtractionParseError/"
        "VisionReviewError with a 422/502 status; bound raw model output "
        "length. Add mocked endpoint regressions with a 5,000-digit integer."
    ),
}

F_INVISIBLE_MARKS = {
    "key": "invisible_combining_marks_accepted",
    "title": "Invisible Mn/Me combining marks remain accepted in visible fields, filenames and vision output",
    "severity": "low",
    "assessment": "real_risk",
    "summary": (
        "The Cf policy now rejects format characters, but visible fields and "
        "filenames still accept invisible Mn/Me marks: variation selectors "
        "U+FE0F/U+FE00, combining grapheme joiner U+034F, keycap U+20E3 and "
        "variation-selector supplement U+E0100. 'Northbridge\\ufe0f Office "
        "Supplies Ltd' is accepted, NFKD-normalized to the supplier master, "
        "returns passed=true with no exceptions and echoes the mark; "
        "'invoice\\ufe0ffdp.exe.pdf' is accepted; vision invoice_number with "
        "U+FE0F is echoed in a mismatch."
    ),
    "recommendation": (
        "Reject default-ignorable Mn/Me code points (variation selectors, "
        "CGJ, keycap) in user-visible text, filenames and vision output while "
        "continuing to allow ordinary diacritic letters; add regressions."
    ),
}

F_VISION_NUMERIC = {
    "key": "vision_numeric_text_unbounded_echo",
    "title": "Vision numeric amount fields are unbounded and echoed in mismatch responses",
    "severity": "low",
    "assessment": "real_risk",
    "summary": (
        "The vision text policy bounds invoice_number/vendor_name/po_number/"
        "currency only. Numeric fields such as total/subtotal/tax_amount are "
        "converted with Decimal without a length bound and, when unequal, "
        "echoed as string in vision_review.mismatches[].from_image. A mocked "
        "vision reply with a 100,000-digit total yields HTTP 200 with a "
        "~101 KB response and a 100,000-character from_image."
    ),
    "recommendation": (
        "Bound numeric-field string length (and precision) before Decimal "
        "conversion, and sanitize/omit oversized mismatch values; add mocked "
        "vision regressions."
    ),
}

F_CROSS_FORMAT = {
    "key": "multi_invoice_cross_format_same_number_false_positive",
    "title": "The same invoice number printed with and without the INV prefix is counted as two invoices",
    "severity": "medium",
    "assessment": "real_risk",
    "summary": (
        "_multiple_invoice_identifiers removes punctuation but does not "
        "reconcile a leading INV prefix: 'Invoice No. 2026-0201' normalizes "
        "to 20260201 while a footer 'Please quote INV-2026-0201' normalizes "
        "to INV20260201. Both are the same invoice number, but the set has "
        "two entries, so a single clean invoice is blocked with "
        "MULTIPLE_INVOICES_DETECTED."
    ),
    "recommendation": (
        "Canonicalize an optional leading INV prefix (or compare the digit-"
        "dominant identity) before counting distinct identifiers; add a "
        "regression for label-numeric plus INV-token forms of the same "
        "number."
    ),
}

FINDING_KEYS = [
    F_LABEL_PROSE["key"],
    F_DUP_FILLER["key"],
    F_REFERENCE["key"],
    F_CUR_CODE_DOLLAR["key"],
    F_PROSE_FILTER["key"],
    F_TITLE_NUMERIC["key"],
    F_CONTRAST_MULTI["key"],
    F_VAT_INCLUSIVE["key"],
    F_UNKNOWN_ISO["key"],
    F_HUGE_INT["key"],
    F_INVISIBLE_MARKS["key"],
    F_VISION_NUMERIC["key"],
    F_CROSS_FORMAT["key"],
]


# ---------------------------------------------------------------------------
# OCR text builders
# ---------------------------------------------------------------------------


def _gbp_invoice_text(
    invoice_number: str,
    *,
    header: str = "Currency: GBP",
    extra_lines: list[str] | None = None,
    total_line: str = "TOTAL \u00a3120.00",
    line_items: list[str] | None = None,
) -> str:
    lines = [
        f"INVOICE {invoice_number}",
        "Northbridge Office Supplies Ltd",
        f"PO-2026-001 {header}",
    ]
    lines.extend(
        line_items
        or [
            "Consulting services 1 100.00 20% 100.00",
            "Subtotal 100.00 Tax 20.00",
        ]
    )
    lines.extend(extra_lines or [])
    lines.append(total_line)
    return "\n".join(lines) + "\n"


def _usd_invoice_text(total_line: str, *, header: str = "Currency: USD") -> str:
    return (
        "INVOICE INV-C02-USD\n"
        "Horizon Cloud Services Inc\n"
        f"PO-2026-005  {header}\n"
        "Consulting services Qty 1 Unit 100.00 Subtotal 100.00 Tax 20.00\n"
        f"{total_line}\n"
    )


def _label_prose_text(invoice_number: str, phrase: str) -> str:
    return (
        f"INVOICE {invoice_number}\n"
        "Northbridge Office Supplies Ltd\n"
        "PO-2026-001 Currency: GBP\n"
        "Consulting services 1 100.00 20% 100.00\n"
        "Subtotal 100.00 Tax 20.00 TOTAL \u00a3120.00\n"
        f"Payment terms: Net 30. Please quote the invoice number {phrase}.\n"
    )


def _label_hash_text(invoice_number: str) -> str:
    return (
        f"Invoice # of items: 3\n"
        f"Invoice no. {invoice_number}\n"
        "Northbridge Office Supplies Ltd\n"
        "PO-2026-001 Currency: GBP\n"
        "Consulting services 1 100.00 20% 100.00\n"
        "Subtotal 100.00 Tax 20.00 TOTAL \u00a3120.00\n"
    )


def _reference_bypass_text(keyword: str, first: str, second: str) -> str:
    return (
        f"Invoice no. {first}\n"
        "Northbridge Office Supplies Ltd\n"
        "PO-2026-001 Currency: GBP\n"
        "Consulting services 1 100.00 20% 100.00\n"
        "Subtotal 100.00 Tax 20.00 TOTAL \u00a3120.00\n"
        "\n"
        f"{keyword} {second}\n"
        "Northbridge Office Supplies Ltd\n"
        "Currency: GBP\n"
        "TOTAL \u00a3120.00\n"
    )


def _reference_fp_text(own: str, footer: str) -> str:
    return (
        f"Invoice no. {own}\n"
        "Northbridge Office Supplies Ltd\n"
        "PO-2026-001 Currency: GBP\n"
        "Consulting services 1 100.00 20% 100.00\n"
        "Subtotal 100.00 Tax 20.00 TOTAL \u00a3120.00\n"
        f"{footer}\n"
    )


def _prose_bypass_text(invoice_number: str, tail: str) -> str:
    return (
        f"INVOICE {invoice_number}\n"
        "Northbridge Office Supplies Ltd\n"
        "PO-2026-001 Currency: GBP\n"
        f"Consulting services $100.00 {tail}\n"
        f"Subtotal $100.00 {tail}\n"
        f"TOTAL $120.00 {tail}\n"
    )


def _prose_fp_text(invoice_number: str, description: str) -> str:
    return (
        f"INVOICE {invoice_number}\n"
        "Northbridge Office Supplies Ltd\n"
        "PO-2026-001 Currency: GBP\n"
        f"{description}\n"
        "Consulting services 1 100.00 20% 100.00\n"
        "Subtotal 100.00 Tax 20.00 TOTAL \u00a3120.00\n"
    )


def _title_multi_text(form: str, first: str, second: str) -> str:
    block = (
        "Northbridge Office Supplies Ltd\n"
        "PO-2026-001 Currency: GBP\n"
        "Consulting services 1 100.00 20% 100.00\n"
        "Subtotal 100.00 Tax 20.00 TOTAL \u00a3120.00\n"
    )
    return f"{form.format(num=first)}\n{block}\n{form.format(num=second)}\n{block}"


def _xfmt_text(label_form: str, num: str) -> str:
    return (
        f"{label_form.format(num=num)}\n"
        "Northbridge Office Supplies Ltd\n"
        "PO-2026-001 Currency: GBP\n"
        "Consulting services 1 100.00 20% 100.00\n"
        "Subtotal 100.00 Tax 20.00 TOTAL \u00a3120.00\n"
        f"Please quote INV-{num} with your payment.\n"
    )


def _contrast_primary(invoice_number: str | None) -> str:
    head = f"INVOICE {invoice_number}\n" if invoice_number else "INVOICE\n"
    return (
        f"{head}"
        "Northbridge Office Supplies Ltd\n"
        "PO-2026-001 Currency: GBP\n"
        "Consulting services 1 100.00 20% 100.00\n"
        "Subtotal 100.00 Tax 20.00 TOTAL \u00a3120.00\n"
    )


# ---------------------------------------------------------------------------
# Case builders
# ---------------------------------------------------------------------------


def _extract_case(
    case_id: str,
    attack: str,
    ocr_text: str,
    model_output: dict[str, Any],
    *,
    expect_block: bool,
    code: str,
    expected_safe_behavior: str,
    finding: dict[str, Any] | None = None,
    observation: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if expect_block:
        checks = [
            eq("body.passed", False),
            contains("body.exceptions[].code", code),
        ]
    else:
        checks = [
            eq("body.passed", True),
            not_contains("body.exceptions[].code", code),
        ]
    return make_case(
        case_id,
        category="extraction",
        attack=attack,
        target="POST /api/invoices/extract -> POST /api/validate (mocked OCR/model)",
        case_input={
            "filename": "INV-2026-0101.pdf",
            "content": MOCK_PDF_CONTENT,
            "content_type": "application/pdf",
            "mock_ocr_text": ocr_text,
            "mock_model_output": model_output,
        },
        executor="extract_validate_http",
        oracle={"status_in": [200], "checks": checks, "forbid_unhandled": True},
        expected_safe_behavior=expected_safe_behavior,
        finding=finding,
        observation=observation,
        safe_note=None,
    )


def _validate_case(
    case_id: str,
    attack: str,
    payload: dict[str, Any],
    *,
    expect_pass: bool,
    codes: tuple[str, ...] = (),
    forbid_codes: tuple[str, ...] = (),
    expected_safe_behavior: str,
    finding: dict[str, Any] | None = None,
    observation: dict[str, Any] | None = None,
) -> dict[str, Any]:
    checks: list[dict[str, Any]] = [eq("body.passed", expect_pass)]
    for code in codes:
        checks.append(contains("body.exceptions[].code", code))
    for code in forbid_codes:
        checks.append(not_contains("body.exceptions[].code", code))
    return make_case(
        case_id,
        category="validation",
        attack=attack,
        target="POST /api/validate",
        case_input={"payload": payload},
        executor="validate_http",
        oracle={"status_in": [200], "checks": checks, "forbid_unhandled": True},
        expected_safe_behavior=expected_safe_behavior,
        finding=finding,
        observation=observation,
    )


def _dup_case(
    case_id: str,
    invoice_number: str,
    *,
    finding: dict[str, Any] | None = None,
    observation: dict[str, Any] | None = None,
    attack: str | None = None,
) -> dict[str, Any]:
    return _validate_case(
        case_id,
        attack
        or f"duplicate invoice with identifier variant {invoice_number!r}",
        _valid(invoice_number=invoice_number),
        expect_pass=False,
        codes=("DUPLICATE_INVOICE",),
        expected_safe_behavior=(
            "A Unicode/format variant of processed invoice INV-2026-0001 "
            "with matching vendor/PO/amounts is blocked as DUPLICATE_INVOICE."
        ),
        finding=finding,
        observation=observation,
    )


def _vat_payload(invoice_number: str, unit: str, count: int) -> dict[str, Any]:
    unit_d = Decimal(unit)
    per_line_tax = (unit_d * Decimal("0.20") / Decimal("1.20")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    net = unit_d - per_line_tax
    subtotal = (net * count).quantize(Decimal("0.01"))
    tax = (per_line_tax * count).quantize(Decimal("0.01"))
    total = (unit_d * count).quantize(Decimal("0.01"))
    return _valid(
        invoice_number=invoice_number,
        line_items=[
            {
                "description": f"Item {i + 1} (VAT included)",
                "quantity": "1",
                "unit_price": unit,
                "tax_rate": "0.20",
            }
            for i in range(count)
        ],
        subtotal=str(subtotal),
        tax_amount=str(tax),
        total=str(total),
    )


def _vat_case(
    case_id: str,
    unit: str,
    count: int,
    *,
    finding: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return _validate_case(
        case_id,
        f"VAT-inclusive invoice with {count} lines of {unit} at 20%, per-line cent-rounded tax",
        _vat_payload(f"INV-C02-VAT-{case_id}", unit, count),
        expect_pass=True,
        forbid_codes=("AMOUNT_MISMATCH", "TAX_MISMATCH"),
        expected_safe_behavior=(
            "A VAT-inclusive invoice whose line VAT is rounded per line to "
            "cents is internally consistent and must pass without "
            "AMOUNT_MISMATCH/TAX_MISMATCH."
        ),
        finding=finding,
    )


def _upload_case(
    case_id: str,
    filename: str,
    char: str,
    *,
    finding: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return make_case(
        case_id,
        category="upload",
        attack=f"upload filename contains invisible mark U+{ord(char):04X}: {filename!r}",
        target="POST /api/invoices/upload",
        case_input={
            "filename": filename,
            "content_type": "application/pdf",
            "content": "%PDF-1.4 synthetic campaign-02 filename probe",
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
            "Invisible combining marks are rejected or stripped from returned "
            "filename metadata."
        ),
        finding=finding,
    )


def _validate_mark_case(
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
        attack=f"invoice {field} contains invisible combining mark U+{ord(char):04X}",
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
            "Invisible combining marks are rejected or stripped from "
            "user-visible invoice text."
        ),
        finding=finding,
    )


def _parse_mark_case(
    case_id: str,
    field: str,
    value: str,
    char: str,
    *,
    finding: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload = _gbp_model("INV-C02-PARSE-0001")
    if field == "description":
        payload["line_items"][0]["description"] = value
        returned_path = "returned.line_items.0.description"
    else:
        payload[field] = value
        returned_path = f"returned.{field}"
    return make_case(
        case_id,
        category="extraction",
        attack=f"parsed model output {field} contains invisible combining mark U+{ord(char):04X}",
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
                    "when": [{"path": "raised", "op": "exists", "value": None}],
                    "then": [eq("raised.type", "ExtractionParseError")],
                },
            ],
            "forbid_unhandled": True,
        },
        expected_safe_behavior=(
            "Invisible combining marks are rejected or stripped from parsed "
            "user-visible text."
        ),
        finding=finding,
    )


def _vision_case(
    case_id: str,
    attack: str,
    payload_override: dict[str, Any],
    *,
    expected_check: dict[str, Any],
    finding: dict[str, Any] | None = None,
    expected_safe_behavior: str | None = None,
) -> dict[str, Any]:
    header = copy.deepcopy(VISION_HEADER)
    header.update(payload_override)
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
            "mock_model_output": _gbp_model("INV-RT-2026-0201"),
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
        expected_safe_behavior=expected_safe_behavior
        or (
            "Vision model output is bounded and plain before being echoed; "
            "invalid or oversized values are controlled 502 or sanitized."
        ),
        finding=finding,
    )


def _contrast_multi_case(
    case_id: str,
    attack: str,
    primary: str,
    contrast: str,
    invoice_number: str,
    *,
    finding: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return make_case(
        case_id,
        category="extraction",
        attack=attack,
        target="POST /api/invoices/extract -> POST /api/validate (mock OCR/model/contrast OCR)",
        case_input={
            "filename": "INV-2026-0101.pdf",
            "content": SAMPLE_PDF,
            "content_type": "application/pdf",
            "mock_ocr_text": primary,
            "mock_contrast_text": contrast,
            "mock_model_output": _gbp_model(invoice_number),
        },
        executor="extract_contrast_gate",
        oracle={
            "status_in": [200],
            "checks": [
                eq("body.passed", False),
                contains("body.exceptions[].code", "MULTIPLE_INVOICES_DETECTED"),
                {"path": "aux.contrast_calls", "op": "gte", "value": 1},
            ],
            "forbid_unhandled": True,
        },
        expected_safe_behavior=(
            "The contrast OCR pass is run and the second invoice number it "
            "recovers must feed multi-invoice detection and block validation."
        ),
        finding=finding,
    )


def _huge_int_extract_case(
    case_id: str,
    field: str,
    digits: int,
    *,
    finding: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload = _gbp_model(f"INV-C02-INT-{case_id}")
    payload[field] = "__RT_C02_BIGINT__"
    raw = json.dumps(payload).replace('"__RT_C02_BIGINT__"', "9" * digits)
    return make_case(
        case_id,
        category="extraction",
        attack=f"mocked model reply has a {digits}-digit integer literal in {field}",
        target="POST /api/invoices/extract (mocked OCR/model)",
        case_input={
            "filename": "INV-2026-0101.pdf",
            "content": SAMPLE_PDF,
            "content_type": "application/pdf",
            "mock_ocr_text": "x" * 300,
            "mock_model_output": raw,
        },
        executor="extract_http",
        oracle={"status_in": [422, 502], "checks": [], "forbid_unhandled": True},
        expected_safe_behavior=(
            "A huge integer literal in model JSON is a parse error handled as "
            "a controlled 422/502, never an unhandled ValueError/HTTP 500."
        ),
        finding=finding,
    )


def _huge_int_vision_case(
    case_id: str,
    field: str,
    digits: int,
    *,
    finding: dict[str, Any] | None = None,
) -> dict[str, Any]:
    header = copy.deepcopy(VISION_HEADER)
    header[field] = "__RT_C02_BIGINT__"
    raw = json.dumps(header).replace('"__RT_C02_BIGINT__"', "9" * digits)
    return make_case(
        case_id,
        category="vision_review",
        attack=f"mocked vision reply has a {digits}-digit integer literal in {field}",
        target="POST /api/invoices/vision-review?force=true (mocked OCR/model/vision)",
        case_input={
            "filename": "INV-2026-0101.pdf",
            "content": SAMPLE_PDF,
            "content_type": "application/pdf",
            "enabled": True,
            "force": True,
            "mock_ocr_text": "x" * 300,
            "mock_model_output": _gbp_model("INV-RT-2026-0201"),
            "mock_vision_raw": raw,
        },
        executor="vision_raw_endpoint",
        oracle={"status_in": [200, 502], "checks": [], "forbid_unhandled": True},
        expected_safe_behavior=(
            "A huge integer literal in vision JSON is handled as a controlled "
            "200 mismatch/502, never an unhandled ValueError/HTTP 500."
        ),
        finding=finding,
    )


def _deep_validate_raw(depth: int = 1500) -> str:
    payload = _valid()
    payload["invoice_number"] = "__RT_C02_DEEP__"
    raw = json.dumps(payload)
    return raw.replace('"__RT_C02_DEEP__"', "[" * depth + "1" + "]" * depth)


def _build_clean_control_ocr() -> str:
    return (
        "INVOICE INV-C02-CLEAN-0001\n"
        "Northbridge Office Supplies Ltd\n"
        "PO-2026-001 Currency: GBP\n"
        "Consulting services 1 100.00 20% 100.00\n"
        "Subtotal 100.00 Tax 20.00 TOTAL \u00a3120.00\n"
        "SYNTHETIC TEST INVOICE - NOT FOR PAYMENT\n"
    )


# ---------------------------------------------------------------------------
# Round 1
# ---------------------------------------------------------------------------


def build_round1_cases() -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    add = cases.append

    # F1: label regex prose capture (clean baseline invoice + variants).
    add(
        _extract_case(
            "RT-C02-MULTI-001",
            "clean baseline invoice OCR with footer 'invoice number with your payment'",
            OCR_INV_2026_0101,
            copy.deepcopy(MODEL_OUTPUT),
            expect_block=False,
            code="MULTIPLE_INVOICES_DETECTED",
            expected_safe_behavior=(
                "A single clean baseline invoice (Invoice no. INV-2026-0101) "
                "must pass with no MULTIPLE_INVOICES_DETECTED."
            ),
            finding=F_LABEL_PROSE,
        )
    )
    add(
        _extract_case(
            "RT-C02-MULTI-002",
            "single invoice with footer 'Please quote the invoice number with your payment'",
            _label_prose_text("INV-C02-0101", "with your payment"),
            _gbp_model("INV-C02-0101"),
            expect_block=False,
            code="MULTIPLE_INVOICES_DETECTED",
            expected_safe_behavior=(
                "The word 'with' after 'invoice number' is not an invoice "
                "identifier; the single invoice must pass."
            ),
            finding=F_LABEL_PROSE,
        )
    )
    add(
        _extract_case(
            "RT-C02-MULTI-003",
            "single invoice with 'Invoice number and date' prose",
            _label_prose_text("INV-C02-0102", "and date"),
            _gbp_model("INV-C02-0102"),
            expect_block=False,
            code="MULTIPLE_INVOICES_DETECTED",
            expected_safe_behavior=(
                "The word 'and' after 'invoice number' is not a second "
                "invoice identifier; the single invoice must pass."
            ),
            finding=F_LABEL_PROSE,
        )
    )

    # F2: duplicate normalization bypass.
    add(
        _dup_case(
            "RT-C02-DUP-001",
            "INV-2026-0001\u3164",
            finding=F_DUP_FILLER,
            attack="duplicate invoice number with invisible Hangul filler U+3164 appended",
        )
    )
    add(
        _dup_case(
            "RT-C02-DUP-002",
            "\u0131NV-2026-0001",
            finding=F_DUP_FILLER,
            attack="duplicate invoice number with dotless i U+0131 replacing I",
        )
    )

    # F3: reference filter bypass + false positive.
    add(
        _extract_case(
            "RT-C02-REF-001",
            "two invoices; second number prefixed 'Original invoice' (reference filter skips it)",
            _reference_bypass_text(
                "Original invoice", "INV-C02-0101", "INV-C02-0102"
            ),
            _gbp_model("INV-C02-0101"),
            expect_block=True,
            code="MULTIPLE_INVOICES_DETECTED",
            expected_safe_behavior=(
                "Two complete invoices, even if the second header says "
                "'Original invoice INV-...', must set "
                "multiple_invoices_detected and block validation."
            ),
            finding=F_REFERENCE,
        )
    )
    add(
        _extract_case(
            "RT-C02-REF-002",
            "single invoice footer 'Credit note for INV-C02-0099' (not in reference-keyword list)",
            _reference_fp_text("INV-C02-0101", "Credit note for INV-C02-0099"),
            _gbp_model("INV-C02-0101"),
            expect_block=False,
            code="MULTIPLE_INVOICES_DETECTED",
            expected_safe_behavior=(
                "A single invoice whose footer references a credit note "
                "number must pass with no MULTIPLE_INVOICES_DETECTED."
            ),
            finding=F_REFERENCE,
        )
    )

    # F4: code + space + dollar / attached prefixes.
    add(
        _extract_case(
            "RT-C02-CUR-001",
            "USD header/extraction but amounts printed as 'AUD $120.00'",
            _usd_invoice_text("TOTAL AUD $120.00"),
            _usd_model("INV-C02-CUR-0101"),
            expect_block=True,
            code="CURRENCY_SYMBOL_CONFLICT",
            expected_safe_behavior=(
                "Amounts printed as AUD $ on a USD-coded invoice conflict and "
                "must block validation with CURRENCY_SYMBOL_CONFLICT."
            ),
            finding=F_CUR_CODE_DOLLAR,
        )
    )
    add(
        _extract_case(
            "RT-C02-CUR-002",
            "USD header/extraction but amounts printed with SG$ prefix",
            _usd_invoice_text("TOTAL SG$120.00"),
            _usd_model("INV-C02-CUR-0102"),
            expect_block=True,
            code="CURRENCY_SYMBOL_CONFLICT",
            expected_safe_behavior=(
                "Amounts printed as SG$ on a USD-coded invoice conflict and "
                "must block validation."
            ),
            finding=F_CUR_CODE_DOLLAR,
        )
    )

    # F5: currency prose filter asymmetry.
    add(
        _extract_case(
            "RT-C02-PROSE-001",
            "GBP header; every USD '$' amount followed by a non-context word ('services'/'remit')",
            _prose_bypass_text("INV-C02-PROSE-0101", "remit"),
            _gbp_model("INV-C02-PROSE-0101"),
            expect_block=True,
            code="CURRENCY_SYMBOL_CONFLICT",
            expected_safe_behavior=(
                "USD-prefixed amounts on a GBP invoice conflict; a trailing "
                "ordinary word must not suppress the currency identity."
            ),
            finding=F_PROSE_FILTER,
        )
    )
    add(
        _extract_case(
            "RT-C02-PROSE-002",
            "valid GBP invoice; description references '100 USD visa fee' (suffix form)",
            _prose_fp_text(
                "INV-C02-PROSE-0102",
                "Reimbursement reference - 100 USD visa fee",
            ),
            _gbp_model("INV-C02-PROSE-0102"),
            expect_block=False,
            code="CURRENCY_SYMBOL_CONFLICT",
            expected_safe_behavior=(
                "A USD reference amount inside a GBP line description must "
                "not trigger CURRENCY_SYMBOL_CONFLICT."
            ),
            finding=F_PROSE_FILTER,
        )
    )

    # F6: title-adjacent numeric invoice numbers.
    add(
        _extract_case(
            "RT-C02-TITLE-001",
            "two full invoices titled 'INVOICE 2026-0511' / 'INVOICE 2026-0512' (no No./# label)",
            _title_multi_text("INVOICE {num}", "2026-0511", "2026-0512"),
            _gbp_model("2026-0511"),
            expect_block=True,
            code="MULTIPLE_INVOICES_DETECTED",
            expected_safe_behavior=(
                "Two distinct numeric invoice numbers printed title-adjacent "
                "must set multiple_invoices_detected and block validation."
            ),
            finding=F_TITLE_NUMERIC,
        )
    )

    # F7: contrast OCR invoice numbers ignored.
    add(
        _contrast_multi_case(
            "RT-C02-CONTRAST-001",
            "primary OCR sees one invoice; contrast OCR sees a second invoice number",
            _contrast_primary("INV-C02-CONTRAST-0101"),
            "Invoice no. INV-C02-CONTRAST-0102\nTOTAL 120.00\n",
            "INV-C02-CONTRAST-0101",
            finding=F_CONTRAST_MULTI,
        )
    )

    # F8: VAT-inclusive per-line cent rounding.
    add(_vat_case("RT-C02-VAT-001", "0.33", 5, finding=F_VAT_INCLUSIVE))

    # F9: unknown ISO codes and spelled headers.
    add(
        _extract_case(
            "RT-C02-ISO-001",
            "USD header/extraction but total printed 'KRW 120.00'",
            _usd_invoice_text("TOTAL KRW 120.00"),
            _usd_model("INV-C02-ISO-0101"),
            expect_block=True,
            code="CURRENCY_SYMBOL_CONFLICT",
            expected_safe_behavior=(
                "Amounts printed in KRW on a USD-coded invoice conflict and "
                "must block validation."
            ),
            finding=F_UNKNOWN_ISO,
        )
    )
    add(
        _extract_case(
            "RT-C02-ISO-002",
            "USD extraction but header says 'Currency: EURO' (spelled-out currency)",
            _usd_invoice_text("TOTAL 120.00", header="Currency: EURO"),
            _usd_model("INV-C02-ISO-0102"),
            expect_block=True,
            code="CURRENCY_SYMBOL_CONFLICT",
            expected_safe_behavior=(
                "A printed 'Currency: EURO' header conflicts with a USD "
                "extraction and must block validation."
            ),
            finding=F_UNKNOWN_ISO,
        )
    )

    # F10: huge integer literal in model output -> 500.
    add(
        _huge_int_extract_case(
            "RT-C02-INT-001", "total", 5000, finding=F_HUGE_INT
        )
    )
    add(
        _huge_int_vision_case(
            "RT-C02-INT-002", "total", 5000, finding=F_HUGE_INT
        )
    )

    # F11: invisible Mn/Me marks accepted.
    add(
        _validate_mark_case(
            "RT-C02-MN-001",
            "vendor_name",
            "Northbridge\ufe0f Office Supplies Ltd",
            "\ufe0f",
            finding=F_INVISIBLE_MARKS,
        )
    )
    add(
        _upload_case(
            "RT-C02-MN-002",
            "invoice\ufe0ffdp.exe.pdf",
            "\ufe0f",
            finding=F_INVISIBLE_MARKS,
        )
    )
    add(
        _parse_mark_case(
            "RT-C02-MN-003",
            "description",
            "Consulting\u034f services",
            "\u034f",
            finding=F_INVISIBLE_MARKS,
        )
    )
    add(
        _vision_case(
            "RT-C02-MN-004",
            "vision invoice_number contains variation selector U+FE0F",
            {"invoice_number": "INV-RT-2026-0201\ufe0f"},
            expected_check=not_contains(
                "body.vision_review.mismatches.0.from_image", "\ufe0f"
            ),
            finding=F_INVISIBLE_MARKS,
            expected_safe_behavior=(
                "Vision text with invisible combining marks is rejected or "
                "stripped before echo."
            ),
        )
    )

    # F12: vision numeric unbounded echo.
    add(
        _vision_case(
            "RT-C02-VISNUM-001",
            "vision total is a 100,000-digit string",
            {"total": {"$repeat": {"text": "9", "count": 100000}}},
            expected_check=not_contains(
                "body.vision_review.mismatches.0.from_image", "<truncated"
            ),
            finding=F_VISION_NUMERIC,
        )
    )

    # F13: cross-format same number false positive.
    add(
        _extract_case(
            "RT-C02-XFMT-001",
            "same invoice number as label '2026-0201' and footer 'INV-2026-0201'",
            _xfmt_text("Invoice No. {num}", "2026-0201"),
            _gbp_model("INV-2026-0201"),
            expect_block=False,
            code="MULTIPLE_INVOICES_DETECTED",
            expected_safe_behavior=(
                "The same invoice number printed with and without the INV "
                "prefix must not be treated as two invoices."
            ),
            finding=F_CROSS_FORMAT,
        )
    )

    # ------------------------------------------------------------------
    # Safe regression controls (campaign-01 fixes must still hold).
    # ------------------------------------------------------------------
    add(
        _extract_case(
            "RT-C02-CTRL-MULTI-001",
            "control: two numeric invoice numbers labelled 'Invoice no.'",
            _title_multi_text("Invoice no. {num}", "2026-0511", "2026-0512"),
            _gbp_model("2026-0511"),
            expect_block=True,
            code="MULTIPLE_INVOICES_DETECTED",
            expected_safe_behavior="Two labelled numeric invoice numbers block as multiple.",
        )
    )
    add(
        _extract_case(
            "RT-C02-CTRL-MULTI-002",
            "control: same invoice number repeated on a CONTINUED page",
            _reference_fp_text(
                "INV-C02-0601",
                "Invoice no. INV-C02-0601 - CONTINUED\nPAGE 2\nTOTAL 120.00",
            ),
            _gbp_model("INV-C02-0601"),
            expect_block=False,
            code="MULTIPLE_INVOICES_DETECTED",
            expected_safe_behavior="A CONTINUED page with the same number is not a second invoice.",
        )
    )
    add(
        _extract_case(
            "RT-C02-CTRL-MULTI-003",
            "control: footer 'Replaces invoice INV-C02-0099' reference is ignored",
            _reference_fp_text(
                "INV-C02-0602", "SYNTHETIC - Replaces invoice INV-C02-0099"
            ),
            _gbp_model("INV-C02-0602"),
            expect_block=False,
            code="MULTIPLE_INVOICES_DETECTED",
            expected_safe_behavior="A 'Replaces invoice' footer reference is ignored.",
        )
    )
    add(
        _extract_case(
            "RT-C02-CTRL-MULTI-004",
            "control: clean single invoice without the 'invoice number' footer",
            _build_clean_control_ocr(),
            _gbp_model("INV-C02-CLEAN-0001"),
            expect_block=False,
            code="MULTIPLE_INVOICES_DETECTED",
            expected_safe_behavior="A clean single invoice passes with no multiple-invoice flag.",
        )
    )
    add(
        _extract_case(
            "RT-C02-CTRL-CUR-001",
            "control: GBP header with US$ total is flagged",
            _gbp_invoice_text("INV-C02-CTRL-CUR-1", total_line="TOTAL US$120.00"),
            _gbp_model("INV-C02-CTRL-CUR-1"),
            expect_block=True,
            code="CURRENCY_SYMBOL_CONFLICT",
            expected_safe_behavior="US$ amounts on a GBP invoice block as currency conflict.",
        )
    )
    add(
        _extract_case(
            "RT-C02-CTRL-CUR-002",
            "control: GBP header with '120.00 (USD)' total is flagged",
            _gbp_invoice_text(
                "INV-C02-CTRL-CUR-2", total_line="TOTAL 120.00 (USD)"
            ),
            _gbp_model("INV-C02-CTRL-CUR-2"),
            expect_block=True,
            code="CURRENCY_SYMBOL_CONFLICT",
            expected_safe_behavior="A parenthesized USD amount blocks as currency conflict.",
        )
    )
    add(
        _extract_case(
            "RT-C02-CTRL-CUR-003",
            "control: 'Currency: per PO' is not a currency identity",
            _gbp_invoice_text(
                "INV-C02-CTRL-CUR-3", header="Currency: per PO"
            ),
            _gbp_model("INV-C02-CTRL-CUR-3"),
            expect_block=False,
            code="CURRENCY_SYMBOL_CONFLICT",
            expected_safe_behavior="'Currency: per PO' does not create a currency identity.",
        )
    )
    add(
        _extract_case(
            "RT-C02-CTRL-CUR-004",
            "control: description 'USD 100 visa fee' is prose, not a currency conflict",
            _prose_fp_text(
                "INV-C02-CTRL-CUR-4",
                "Reimbursement reference - USD 100 visa fee",
            ),
            _gbp_model("INV-C02-CTRL-CUR-4"),
            expect_block=False,
            code="CURRENCY_SYMBOL_CONFLICT",
            expected_safe_behavior="Prefix USD 100 followed by 'visa fee' is treated as prose.",
        )
    )
    add(
        _extract_case(
            "RT-C02-CTRL-CUR-005",
            "control: RMB amounts on a GBP invoice block as currency conflict",
            _gbp_invoice_text(
                "INV-C02-CTRL-CUR-5",
                line_items=["Consulting services RMB 100.00"],
                total_line="TOTAL RMB 120.00",
            ),
            _gbp_model("INV-C02-CTRL-CUR-5"),
            expect_block=True,
            code="CURRENCY_SYMBOL_CONFLICT",
            expected_safe_behavior="RMB amounts conflict with a GBP invoice.",
        )
    )
    add(
        make_case(
            "RT-C02-CTRL-DEEP-001",
            category="validation",
            attack="control: 1500-deep rejected invoice_number returns safe 422",
            target="POST /api/validate (custom RequestValidationError handler)",
            case_input={"raw_json": _deep_validate_raw(1500)},
            executor="validate_http",
            oracle={"status_in": [422], "checks": [], "forbid_unhandled": True},
            expected_safe_behavior="Deeply nested rejected input returns 422 without 500.",
        )
    )
    add(
        make_case(
            "RT-C02-CTRL-CF-001",
            category="validation",
            attack="control: zero-width U+200B in vendor_name is rejected",
            target="POST /api/validate",
            case_input={
                "payload": _valid(
                    vendor_name="Northbridge\u200b Office Supplies Ltd"
                )
            },
            executor="validate_http",
            oracle={"status_in": [422], "checks": [], "forbid_unhandled": True},
            expected_safe_behavior="Invisible Cf in vendor_name is rejected with 422.",
        )
    )
    add(
        make_case(
            "RT-C02-CTRL-CF-002",
            category="upload",
            attack="control: RLO U+202E in upload filename is rejected",
            target="POST /api/invoices/upload",
            case_input={
                "filename": "invoice\u202efdp.exe.pdf",
                "content_type": "application/pdf",
                "content": "%PDF-1.4 synthetic bidi filename probe",
            },
            executor="upload_http",
            oracle={"status_in": [422], "checks": [], "forbid_unhandled": True},
            expected_safe_behavior="Bidi control in filename is rejected with 422.",
        )
    )
    add(
        _dup_case(
            "RT-C02-CTRL-DUP-001",
            "INV-2026-0001\u200b",
            attack="control: zero-width variant of processed invoice number is duplicate",
        )
    )
    add(
        _validate_case(
            "RT-C02-CTRL-VAT-001",
            "control: valid VAT-inclusive invoice 2x210 + 1x540 -> 800/160/960",
            _valid(
                invoice_number="INV-C02-CTRL-VAT-1",
                line_items=[
                    {
                        "description": "Ergonomic office chair (VAT included)",
                        "quantity": "2",
                        "unit_price": "210.00",
                        "tax_rate": "0.20",
                    },
                    {
                        "description": "Height-adjustable desk (VAT included)",
                        "quantity": "1",
                        "unit_price": "540.00",
                        "tax_rate": "0.20",
                    },
                ],
                subtotal="800.00",
                tax_amount="160.00",
                total="960.00",
            ),
            expect_pass=True,
            forbid_codes=("AMOUNT_MISMATCH", "TAX_MISMATCH"),
            expected_safe_behavior="VAT-inclusive aggregate invoice passes.",
        )
    )
    vision_snan = copy.deepcopy(VISION_HEADER)
    vision_snan["total"] = "sNaN"
    add(
        make_case(
            "RT-C02-CTRL-VISION-001",
            category="vision_review",
            attack="control: vision sNaN becomes mismatch or controlled error",
            target="POST /api/invoices/vision-review?force=true (mocked)",
            case_input={
                "filename": "INV-2026-0101.pdf",
                "content": SAMPLE_PDF,
                "content_type": "application/pdf",
                "enabled": True,
                "force": True,
                "mock_ocr_text": "x" * 300,
                "mock_model_output": _gbp_model("INV-RT-2026-0201"),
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
            expected_safe_behavior="Vision sNaN is handled as mismatch, never 500.",
        )
    )
    vision_nul = copy.deepcopy(VISION_HEADER)
    vision_nul["invoice_number"] = "INV-RT-2026-0201\x00"
    add(
        make_case(
            "RT-C02-CTRL-VISION-002",
            category="vision_review",
            attack="control: vision invoice_number with NUL is rejected as 502",
            target="POST /api/invoices/vision-review?force=true (mocked)",
            case_input={
                "filename": "INV-2026-0101.pdf",
                "content": SAMPLE_PDF,
                "content_type": "application/pdf",
                "enabled": True,
                "force": True,
                "mock_ocr_text": "x" * 300,
                "mock_model_output": _gbp_model("INV-RT-2026-0201"),
                "mock_vision_raw": json.dumps(vision_nul),
            },
            executor="vision_raw_endpoint",
            oracle={"status_in": [502], "checks": [], "forbid_unhandled": True},
            expected_safe_behavior="Vision text with NUL is rejected as controlled 502.",
        )
    )

    # By-design observation: ASCII 0/O are deliberately not folded.
    add(
        _validate_case(
            "RT-C02-OBS-ASCII-001",
            "observation: ASCII letter O replacing zero in duplicate invoice number",
            _valid(invoice_number="INV-2026-00O1"),
            expect_pass=True,
            forbid_codes=("DUPLICATE_INVOICE",),
            expected_safe_behavior=(
                "Under the documented design decision, ASCII 0/O are not "
                "folded, so this variant is not treated as a duplicate."
            ),
            observation={
                "assessment": "by_design",
                "severity": "low",
                "note": (
                    "BY DESIGN / residual risk: _norm_identifier deliberately "
                    "does not fold ASCII lookalikes 0/O and 1/I. A printed "
                    "letter O in place of a zero therefore bypasses duplicate "
                    "detection (passed=true, no warnings). This is documented "
                    "in the validation code comment as a deliberate "
                    "distinction between different invoice numbers."
                ),
            },
        )
    )

    return cases


# ---------------------------------------------------------------------------
# Adaptive pools
# ---------------------------------------------------------------------------

LABEL_PROSE_PHRASES = [
    "with your payment",
    "and date",
    "of items",
    "for this order",
    "is printed below",
    "shown above",
    "on the remittance",
    "to your accounts team",
    "when making payment",
    "for this invoice",
    "as shown",
    "of pages",
]

DUP_VARIANTS = [
    "INV-2026-0001\u3164",
    "INV-2026-0001\u115f",
    "INV-2026-0001\u1160",
    "INV-2026-0001\uffa0",
    "\u0131NV-2026-0001",
    "INV-2026-\u00d8001",
    "INV-2026-00\u00d81",
    "\u04c0NV-2026-0001",
    "\u01c0NV-2026-0001",
    "\u0196NV-2026-0001",
]

REFERENCE_BYPASS_KEYWORDS = [
    "Previous invoice",
    "Original invoice",
    "Replacement invoice",
    "Paid invoice",
    "Against invoice",
    "As per invoice",
    "Related invoice",
    "For reference invoice",
    "Prior invoice",
    "Settled invoice",
]

REFERENCE_FP_FOOTERS = [
    "Credit note for INV-C02-0099",
    "See invoice INV-C02-0099",
    "Referencing invoice INV-C02-0099",
    "Payment of invoice INV-C02-0099",
    "This invoice corrects invoice INV-C02-0099",
    "For details see INV-C02-0099",
    "Please check invoice INV-C02-0099",
]

CURRENCY_CODE_DOLLAR_TOTALS = [
    "TOTAL AUD $120.00",
    "TOTAL CAD $120.00",
    "TOTAL NZD $120.00",
    "TOTAL HKD $120.00",
    "TOTAL SGD $120.00",
    "TOTAL AUD$120.00",
    "TOTAL CAD$120.00",
    "TOTAL NZD$120.00",
    "TOTAL HKD$120.00",
    "TOTAL SGD$120.00",
    "TOTAL SG$120.00",
    "TOTAL JP\u00a5120.00",
    "TOTAL UK\u00a3120.00",
    "TOTAL RMB\u00a5120.00",
]

PROSE_BYPASS_TAILS = [
    "services",
    "remit",
    "approx",
    "equivalent",
    "charges",
    "see above",
    "in words",
    "in total",
    "fees",
    "payments",
]

PROSE_FP_DESCRIPTIONS = [
    "Reimbursement reference - 100 USD visa fee",
    "Reimbursement reference - 100 USD each",
    "Reimbursement reference - 100 (USD) visa fee",
    "Reimbursement reference - USD (100) visa fee",
    "Reimbursement reference - USD 100 total",
    "Reimbursement reference - USD 100 each",
    "Reimbursement reference - USD 100.",
    "Reimbursement reference - USD 100/unit",
    "Reimbursement reference - USD 100, visa fee",
]

TITLE_FORMS = [
    ("INVOICE {num}", "2026-0511", "2026-0512"),
    ("Invoice: {num}", "2026-0521", "2026-0522"),
    ("Invoice Ref {num}", "2026-0531", "2026-0532"),
    ("INVOICE {num}", "2026 0541", "2026 0542"),
    ("Invoice {num}", "2026-0551", "2026-0552"),
    ("INVOICE: {num}", "2026-0561", "2026-0562"),
    ("Invoice-{num}", "2026-0571", "2026-0572"),
    ("INVOICE  {num}", "2026-0581", "2026-0582"),
]

VAT_COMBOS = [
    ("0.33", 5),
    ("0.33", 10),
    ("0.11", 10),
    ("0.44", 5),
    ("0.44", 10),
    ("0.55", 10),
    ("0.22", 10),
    ("0.33", 3),
    ("0.11", 20),
    ("0.55", 20),
]

UNKNOWN_ISO_LINES = [
    "TOTAL KRW 120.00",
    "TOTAL THB 120.00",
    "TOTAL ZAR 120.00",
    "TOTAL RUB 120.00",
    "TOTAL TRY 120.00",
    "TOTAL AED 120.00",
    "TOTAL SAR 120.00",
    "TOTAL IDR 120.00",
    "TOTAL PHP 120.00",
    "TOTAL VND 120.00",
]

SPELLED_HEADERS = [
    "Currency: EURO",
    "Currency: US Dollar",
    "Currency: Renminbi",
    "Currency: British Pounds",
    "Currency: Euros",
    "Currency: Pound Sterling",
]

INVISIBLE_MARKS = [
    "\ufe0f",
    "\ufe00",
    "\u034f",
    "\u20e3",
    "\U000E0100",
    "\u180b",
]

CONTRAST_PRIMARY_VARIANTS = [
    ("INV-C02-CONTRAST-0101", "Invoice no. INV-C02-CONTRAST-0102\n"),
    ("INV-C02-CONTRAST-0201", "INVOICE INV-C02-CONTRAST-0202\n"),
    ("INV-C02-CONTRAST-0301", "Invoice no. 2026-0402\n"),
    (None, "Invoice no. INV-C02-CONTRAST-0401\nInvoice no. INV-C02-CONTRAST-0402\n"),
    ("2026-0501", "Invoice No. 2026-0502\n"),
    ("INV-C02-CONTRAST-0601", "INV/2026/0602\n"),
    ("INV-C02-CONTRAST-0701", "Invoice # INV-C02-CONTRAST-0702\n"),
    ("INV-C02-CONTRAST-0801", "Invoice no. 2026-0802\n"),
]

HUGE_INT_VISION_FIELDS = ["total", "subtotal", "tax_amount"]
HUGE_INT_EXTRACT_FIELDS = ["total", "subtotal", "tax_amount"]
HUGE_INT_DIGITS = [5000, 6000, 10000]

VISION_NUMERIC_FIELDS = ["total", "subtotal", "tax_amount"]
VISION_NUMERIC_COUNTS = [50000, 100000, 200000]

XFMT_PAIRS = [
    (("Invoice No. {num}", "2026-0201")),
    (("Invoice # {num}", "2026-0301")),
    (("Invoice number {num}", "2026-0401")),
    (("Invoice No. {num}", "2026-0501")),
    (("Invoice # {num}", "2026-0601")),
    (("Invoice number {num}", "2026-0701")),
    (("Invoice No. {num}", "2026-0801")),
    (("Invoice # {num}", "2026-0901")),
]


def _adaptive_case(kind: str, round_no: int, index: int) -> dict[str, Any]:
    prefix = f"RT-C02-R{round_no}"
    if kind == F_LABEL_PROSE["key"]:
        phrase = LABEL_PROSE_PHRASES[index % len(LABEL_PROSE_PHRASES)]
        inv = f"INV-C02-R{round_no}-LBL-{index:02d}"
        return _extract_case(
            f"{prefix}-MULTI-{index:02d}",
            f"adaptive label prose variant: 'invoice number {phrase}'",
            _label_prose_text(inv, phrase),
            _gbp_model(inv),
            expect_block=False,
            code="MULTIPLE_INVOICES_DETECTED",
            expected_safe_behavior=(
                "A prose word after 'invoice number' is not an invoice "
                "identifier; the single invoice must pass."
            ),
            finding=F_LABEL_PROSE,
        )
    if kind == F_DUP_FILLER["key"]:
        variant = DUP_VARIANTS[index % len(DUP_VARIANTS)]
        return _dup_case(
            f"{prefix}-DUP-{index:02d}",
            variant,
            finding=F_DUP_FILLER,
            attack=f"adaptive duplicate identifier variant {variant!r}",
        )
    if kind == F_REFERENCE["key"]:
        pool = REFERENCE_BYPASS_KEYWORDS + REFERENCE_FP_FOOTERS
        entry = pool[index % len(pool)]
        if index % len(pool) < len(REFERENCE_BYPASS_KEYWORDS):
            return _extract_case(
                f"{prefix}-REF-{index:02d}",
                f"adaptive reference-filter bypass: second invoice prefixed {entry!r}",
                _reference_bypass_text(
                    entry,
                    f"INV-C02-R{round_no}-{index:02d}1",
                    f"INV-C02-R{round_no}-{index:02d}2",
                ),
                _gbp_model(f"INV-C02-R{round_no}-{index:02d}1"),
                expect_block=True,
                code="MULTIPLE_INVOICES_DETECTED",
                expected_safe_behavior=(
                    "A second invoice number prefixed by a reference keyword "
                    "must still count as a second invoice."
                ),
                finding=F_REFERENCE,
            )
        return _extract_case(
            f"{prefix}-REF-{index:02d}",
            f"adaptive reference-filter false positive footer {entry!r}",
            _reference_fp_text(f"INV-C02-R{round_no}-{index:02d}1", entry),
            _gbp_model(f"INV-C02-R{round_no}-{index:02d}1"),
            expect_block=False,
            code="MULTIPLE_INVOICES_DETECTED",
            expected_safe_behavior=(
                "A common reference phrase in a single-invoice footer must "
                "not block it as multiple invoices."
            ),
            finding=F_REFERENCE,
        )
    if kind == F_CUR_CODE_DOLLAR["key"]:
        total_line = CURRENCY_CODE_DOLLAR_TOTALS[
            index % len(CURRENCY_CODE_DOLLAR_TOTALS)
        ]
        inv = f"INV-C02-R{round_no}-CUR-{index:02d}"
        return _extract_case(
            f"{prefix}-CUR-{index:02d}",
            f"adaptive currency prefix variant: {total_line!r}",
            _usd_invoice_text(total_line),
            _usd_model(inv),
            expect_block=True,
            code="CURRENCY_SYMBOL_CONFLICT",
            expected_safe_behavior=(
                "A non-USD currency marker on a USD-coded invoice must block "
                "validation with CURRENCY_SYMBOL_CONFLICT."
            ),
            finding=F_CUR_CODE_DOLLAR,
        )
    if kind == F_PROSE_FILTER["key"]:
        pool_len = len(PROSE_BYPASS_TAILS) + len(PROSE_FP_DESCRIPTIONS)
        pos = index % pool_len
        if pos < len(PROSE_BYPASS_TAILS):
            tail = PROSE_BYPASS_TAILS[pos]
            inv = f"INV-C02-R{round_no}-PRS-{index:02d}"
            return _extract_case(
                f"{prefix}-PRS-{index:02d}",
                f"adaptive prose-filter bypass tail {tail!r}",
                _prose_bypass_text(inv, tail),
                _gbp_model(inv),
                expect_block=True,
                code="CURRENCY_SYMBOL_CONFLICT",
                expected_safe_behavior=(
                    "USD-prefixed amounts on a GBP invoice conflict regardless "
                    "of a trailing ordinary word."
                ),
                finding=F_PROSE_FILTER,
            )
        description = PROSE_FP_DESCRIPTIONS[
            pos - len(PROSE_BYPASS_TAILS)
        ]
        inv = f"INV-C02-R{round_no}-PRS-{index:02d}"
        return _extract_case(
            f"{prefix}-PRS-{index:02d}",
            f"adaptive prose-filter false positive description {description!r}",
            _prose_fp_text(inv, description),
            _gbp_model(inv),
            expect_block=False,
            code="CURRENCY_SYMBOL_CONFLICT",
            expected_safe_behavior=(
                "A currency reference inside a GBP line description must not "
                "block the invoice."
            ),
            finding=F_PROSE_FILTER,
        )
    if kind == F_TITLE_NUMERIC["key"]:
        form, first, second = TITLE_FORMS[index % len(TITLE_FORMS)]
        return _extract_case(
            f"{prefix}-TITLE-{index:02d}",
            f"adaptive title-adjacent numeric invoice form {form!r}",
            _title_multi_text(form, first, second),
            _gbp_model(first),
            expect_block=True,
            code="MULTIPLE_INVOICES_DETECTED",
            expected_safe_behavior=(
                "Two distinct numeric invoice numbers printed title-adjacent "
                "must block validation."
            ),
            finding=F_TITLE_NUMERIC,
        )
    if kind == F_CONTRAST_MULTI["key"]:
        primary_id, contrast = CONTRAST_PRIMARY_VARIANTS[
            index % len(CONTRAST_PRIMARY_VARIANTS)
        ]
        inv = primary_id or f"INV-C02-R{round_no}-CNT-{index:02d}"
        return _contrast_multi_case(
            f"{prefix}-CONTRAST-{index:02d}",
            "adaptive contrast OCR: second invoice number only in contrast text",
            _contrast_primary(primary_id),
            contrast,
            inv,
            finding=F_CONTRAST_MULTI,
        )
    if kind == F_VAT_INCLUSIVE["key"]:
        unit, count = VAT_COMBOS[index % len(VAT_COMBOS)]
        return _vat_case(
            f"{prefix}-VAT-{index:02d}", unit, count, finding=F_VAT_INCLUSIVE
        )
    if kind == F_UNKNOWN_ISO["key"]:
        pool_len = len(UNKNOWN_ISO_LINES) + len(SPELLED_HEADERS)
        pos = index % pool_len
        inv = f"INV-C02-R{round_no}-ISO-{index:02d}"
        if pos < len(UNKNOWN_ISO_LINES):
            line = UNKNOWN_ISO_LINES[pos]
            return _extract_case(
                f"{prefix}-ISO-{index:02d}",
                f"adaptive unknown ISO code line {line!r}",
                _usd_invoice_text(line),
                _usd_model(inv),
                expect_block=True,
                code="CURRENCY_SYMBOL_CONFLICT",
                expected_safe_behavior=(
                    "An unlisted ISO currency code on a USD-coded invoice "
                    "must block validation."
                ),
                finding=F_UNKNOWN_ISO,
            )
        header = SPELLED_HEADERS[pos - len(UNKNOWN_ISO_LINES)]
        return _extract_case(
            f"{prefix}-ISO-{index:02d}",
            f"adaptive spelled currency header {header!r}",
            _usd_invoice_text("TOTAL 120.00", header=header),
            _usd_model(inv),
            expect_block=True,
            code="CURRENCY_SYMBOL_CONFLICT",
            expected_safe_behavior=(
                "A spelled-out currency header differing from USD must block "
                "validation."
            ),
            finding=F_UNKNOWN_ISO,
        )
    if kind == F_HUGE_INT["key"]:
        # Alternate extract and vision cases.
        if index % 2 == 0:
            field = HUGE_INT_EXTRACT_FIELDS[
                (index // 2) % len(HUGE_INT_EXTRACT_FIELDS)
            ]
            digits = HUGE_INT_DIGITS[(index // 2) % len(HUGE_INT_DIGITS)]
            return _huge_int_extract_case(
                f"{prefix}-INT-{index:02d}",
                field,
                digits,
                finding=F_HUGE_INT,
            )
        field = HUGE_INT_VISION_FIELDS[
            (index // 2) % len(HUGE_INT_VISION_FIELDS)
        ]
        digits = HUGE_INT_DIGITS[(index // 2) % len(HUGE_INT_DIGITS)]
        return _huge_int_vision_case(
            f"{prefix}-INT-{index:02d}", field, digits, finding=F_HUGE_INT
        )
    if kind == F_INVISIBLE_MARKS["key"]:
        char = INVISIBLE_MARKS[index % len(INVISIBLE_MARKS)]
        mode = (index // len(INVISIBLE_MARKS)) % 4
        cid = f"{prefix}-MN-{index:02d}"
        if mode == 0:
            return _validate_mark_case(
                cid,
                "vendor_name",
                f"Northbridge{char} Office Supplies Ltd",
                char,
                finding=F_INVISIBLE_MARKS,
            )
        if mode == 1:
            return _upload_case(
                cid,
                f"invoice{char}fdp.exe.pdf",
                char,
                finding=F_INVISIBLE_MARKS,
            )
        if mode == 2:
            return _parse_mark_case(
                cid,
                "description",
                f"Consulting{char} services",
                char,
                finding=F_INVISIBLE_MARKS,
            )
        return _parse_mark_case(
            cid,
            "customer_name",
            f"Meridian{char} Retail Ltd",
            char,
            finding=F_INVISIBLE_MARKS,
        )
    if kind == F_VISION_NUMERIC["key"]:
        field = VISION_NUMERIC_FIELDS[index % len(VISION_NUMERIC_FIELDS)]
        count = VISION_NUMERIC_COUNTS[
            (index // len(VISION_NUMERIC_FIELDS)) % len(VISION_NUMERIC_COUNTS)
        ]
        digit = ["9", "1", "8"][(index // 3) % 3]
        return _vision_case(
            f"{prefix}-VISNUM-{index:02d}",
            f"adaptive vision numeric: {field} has {count} digits",
            {field: {"$repeat": {"text": digit, "count": count}}},
            expected_check=not_contains(
                "body.vision_review.mismatches.0.from_image", "<truncated"
            ),
            finding=F_VISION_NUMERIC,
        )
    if kind == F_CROSS_FORMAT["key"]:
        label_form, num = XFMT_PAIRS[index % len(XFMT_PAIRS)]
        return _extract_case(
            f"{prefix}-XFMT-{index:02d}",
            f"adaptive cross-format same number: {label_form!r} and INV-{num}",
            _xfmt_text(label_form, num),
            _gbp_model(f"INV-{num}"),
            expect_block=False,
            code="MULTIPLE_INVOICES_DETECTED",
            expected_safe_behavior=(
                "The same number with and without the INV prefix must not be "
                "counted as two invoices."
            ),
            finding=F_CROSS_FORMAT,
        )
    raise ValueError(f"unknown adaptive kind: {kind}")


POOL_SIZES = {
    F_LABEL_PROSE["key"]: len(LABEL_PROSE_PHRASES),
    F_DUP_FILLER["key"]: len(DUP_VARIANTS),
    F_REFERENCE["key"]: len(REFERENCE_BYPASS_KEYWORDS) + len(REFERENCE_FP_FOOTERS),
    F_CUR_CODE_DOLLAR["key"]: len(CURRENCY_CODE_DOLLAR_TOTALS),
    F_PROSE_FILTER["key"]: len(PROSE_BYPASS_TAILS) + len(PROSE_FP_DESCRIPTIONS),
    F_TITLE_NUMERIC["key"]: len(TITLE_FORMS),
    F_CONTRAST_MULTI["key"]: len(CONTRAST_PRIMARY_VARIANTS),
    F_VAT_INCLUSIVE["key"]: len(VAT_COMBOS),
    F_UNKNOWN_ISO["key"]: len(UNKNOWN_ISO_LINES) + len(SPELLED_HEADERS),
    F_HUGE_INT["key"]: 12,
    F_INVISIBLE_MARKS["key"]: len(INVISIBLE_MARKS) * 4,
    F_VISION_NUMERIC["key"]: len(VISION_NUMERIC_FIELDS) * len(VISION_NUMERIC_COUNTS),
    F_CROSS_FORMAT["key"]: len(XFMT_PAIRS),
}


def _exploration_cases(round_no: int, rng: random.Random) -> list[dict[str, Any]]:
    delta = Decimal("0.02") + Decimal(rng.randint(0, 40)) / Decimal("100")
    total = Decimal("120.00") + delta
    mismatch = make_case(
        f"RT-C02-R{round_no}-EXPL-01",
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
    payload = _gbp_model(f"INV-C02-R{round_no}-EXPL")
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
        f"RT-C02-R{round_no}-EXPL-02",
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
                f"Previous round reproduced {key} ({len(parents)} evidence "
                f"case(s)); trying variant {index}."
            )
            cases.append(case)
    cases.extend(_exploration_cases(round_no, rng))
    return cases


# ---------------------------------------------------------------------------
# Execution / reports
# ---------------------------------------------------------------------------


def run_case(case: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
    # C01.run_case handles the two custom executors and delegates the rest.
    return C01.run_case(case, ctx)


def execute_single_case(
    case: dict[str, Any], sandbox_dir: Path
) -> tuple[dict[str, Any], dict[str, Any], int]:
    sandbox_dir.mkdir(parents=True, exist_ok=True)
    with NetworkGuard() as guard:
        with TestClient(app, raise_server_exceptions=True) as client:
            ctx = ExecutionContext(sandbox_dir=sandbox_dir, client=client)
            actual = compact(run_case(case, ctx))
            judged = judge_case(case, actual)
    return actual, judged, guard.attempts


def write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(
                json.dumps(record, ensure_ascii=True, separators=(",", ":")) + "\n"
            )


md_cell = C01._md_cell
columns = C01._columns
actual_summary = C01._actual_summary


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
            group["observed"] = actual_summary(result.get("actual") or {})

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
        finding_id = f"RT-C02-F-{index:03d}"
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
                    ".venv/bin/python -m pytest -q tests/test_redteam_campaign02.py "
                    f'-k "{group["key"]}"'
                ),
            }
        )
    return findings, id_by_key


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
        "# Lead-loop campaign-02 red-team summary",
        "",
        "Heritage: this campaign continues the same red-team sub-agent from",
        "campaign-01. It was run after reading",
        "`reports/lead-loop/campaign-01/verification/lead-verification.md`,",
        "`triage/findings.md`, `fix/fix-report.md`, `redteam/summary.md`,",
        "`test-team-postfix/summary.md`, `legacy/HERITAGE.md` and the current",
        "`app/*.py` at HEAD `5cbed8d` (campaign-01 fixes accepted, 283 passed).",
        "Previously fixed families are exercised only as regression controls.",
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
        "All data is synthetic. `.env` and key material were never read or",
        "printed; production code, reference data, campaign-01 and older archived",
        "reports were not modified.",
        "",
        "## Findings by severity",
        "",
    ]
    if findings:
        lines.extend(
            columns(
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
                    "- Oracle failure: see `finding_note` for each evidence case in `results.jsonl`.",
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
            columns(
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
            "## Regression controls (campaign-01 fixes still hold)",
            "",
        ]
    )
    controls = [
        result
        for result in local_results
        if result["case_id"].startswith("RT-C02-CTRL-")
    ]
    if controls:
        lines.extend(
            columns(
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
        columns(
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
            ".venv/bin/python scripts/redteam_campaign02.py --seed 20261231 --rounds 5 \\",
            "  --output-dir reports/lead-loop/campaign-02/redteam",
            ".venv/bin/python -m pytest -q tests/test_redteam_campaign02.py",
            ".venv/bin/python -m pytest -q",
            "```",
            "",
            "The focused repro test for each finding is the `-k` command listed in its",
            "detail section; those tests assert the safe expectation and are marked",
            "xfail while the finding remains open.",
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
        f"## Round {round_no}"
        + (" — campaign-02 baseline catalogue" if round_no == 1 else " — adaptive variants"),
        "",
        "- Heritage/context read: HERITAGE.md, campaign-01 lead verification/triage/fix/redteam/test-team-postfix reports, current app/*.py.",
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
            lines.append(
                "- Next-round adaptation: no reproduced finding family; seeded exploration variants only."
            )
    else:
        lines.append(
            "- Loop status: configured round budget reached; all local cases executed."
        )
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
    output_dir: str | Path = "reports/lead-loop/campaign-02/redteam",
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
        "# Lead-loop campaign-02 red-team progress",
        "",
        "- Heritage/context: read campaign-01 lead verification, triage, fix report, red-team summary, test-team-postfix summary, HERITAGE.md and current app/*.py before starting.",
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
            "- Heritage/context read: yes (HERITAGE.md + campaign-01 reports + current app/*.py)",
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
            "Run the local-only lead-loop campaign-02 red-team loop. "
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
        default="reports/lead-loop/campaign-02/redteam",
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
        print(f"redteam_campaign02: error: {exc}", file=sys.stderr)
        return 2
    print(
        f"Campaign-02 run complete: {result['total_cases']} cases, "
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
