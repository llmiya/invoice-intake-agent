#!/usr/bin/env python3
"""Field-level evaluation of extracted invoices against the synthetic ground truth.

Reads a batch extraction report (default: reports/day03_extraction.json) and the
ground-truth JSON files (default: data/ground_truth/*.json), compares every header
field and every line-item field, then writes:

  - reports/day04_accuracy.md      human-readable per-field accuracy report
  - reports/day04_failures.json    every mismatch (invoice_id, field, expected, actual)

Exit code 0 means the evaluation ran. A failed field is reported, not raised.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# (field name, comparison kind)
HEADER_FIELDS: tuple[tuple[str, str], ...] = (
    ("invoice_number", "text"),
    ("vendor_name", "text"),
    ("vendor_address", "text"),
    ("customer_name", "text"),
    ("invoice_date", "date"),
    ("due_date", "date"),
    ("currency", "currency"),
    ("po_number", "text"),
    ("subtotal", "money"),
    ("tax_amount", "money"),
    ("total", "money"),
)

ITEM_FIELDS: tuple[tuple[str, str], ...] = (
    ("description", "text"),
    ("quantity", "number"),
    ("unit_price", "money"),
    ("tax_rate", "rate"),
)

EMPTY_VALUES = {"", "n/a", "na", "none", "null", "-", "--"}
DATE_FORMATS = (
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%d %B %Y",
    "%d %b %Y",
)


def is_empty(value: Any) -> bool:
    """True for JSON null and the common 'no value' spellings."""
    if value is None:
        return True
    return isinstance(value, str) and value.strip().lower() in EMPTY_VALUES


def normalize_text(value: Any) -> str | None:
    if is_empty(value):
        return None
    return " ".join(str(value).split())


def to_decimal(value: Any) -> Decimal | None:
    """Parse a money/quantity/tax-rate value; strips currency symbols and separators."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float, Decimal)):
        try:
            return Decimal(str(value))
        except InvalidOperation:
            return None
    text = str(value).strip().replace(",", "").replace(" ", "").replace("\u00a0", "")
    text = re.sub(r"[£$€]", "", text)
    if not text:
        return None
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def to_iso_date(value: Any) -> str | None:
    if is_empty(value):
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text = str(value).strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def compare_value(kind: str, expected: Any, actual: Any) -> bool:
    """Decide whether one extracted value is correct.

    Rules:
      - an expected empty/null value matches any empty/null actual value
      - text: trimmed, internal whitespace collapsed, case-sensitive
      - date: parsed and compared as ISO dates (e.g. "18 November 2026" == "2026-11-18")
      - currency: trimmed, case-insensitive
      - money/number/rate: numeric value equality (210.0000 == 210.00)
    """
    if is_empty(expected):
        return is_empty(actual)
    if is_empty(actual):
        return False
    if kind == "text":
        return normalize_text(expected) == normalize_text(actual)
    if kind == "date":
        expected_date = to_iso_date(expected)
        actual_date = to_iso_date(actual)
        return expected_date is not None and expected_date == actual_date
    if kind == "currency":
        return str(expected).strip().upper() == str(actual).strip().upper()
    if kind in {"money", "number", "rate"}:
        expected_number = to_decimal(expected)
        actual_number = to_decimal(actual)
        return (
            expected_number is not None
            and actual_number is not None
            and expected_number == actual_number
        )
    raise ValueError(f"Unknown comparison kind: {kind}")


def representation_differs(kind: str, expected: Any, actual: Any) -> bool:
    """True when the value is correct but written in a different string form."""
    if is_empty(expected) or is_empty(actual):
        return False
    if kind == "text":
        return normalize_text(expected) != normalize_text(actual)
    if kind in {"money", "number", "rate"}:
        return str(expected).strip() != str(actual).strip()
    if kind == "date":
        return str(expected).strip() != str(actual).strip()
    if kind == "currency":
        return str(expected).strip() != str(actual).strip()
    return str(expected).strip() != str(actual).strip()


def load_predictions(path: Path) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("Extraction report must be a JSON list of records.")
    return data


def load_ground_truth(directory: Path) -> dict[str, dict[str, Any]]:
    truth: dict[str, dict[str, Any]] = {}
    for path in sorted(directory.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        invoice_id = data.get("invoice_id") or path.stem
        truth[invoice_id] = data
    if not truth:
        raise ValueError(f"No ground-truth JSON files found in {directory}")
    return truth


def evaluate(
    predictions: list[dict[str, Any]],
    ground_truth: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Compare every prediction field against the ground truth."""
    by_id: dict[str, dict[str, Any]] = {}
    for record in predictions:
        if isinstance(record, dict) and record.get("invoice_id"):
            by_id[str(record["invoice_id"])] = record

    field_stats: dict[str, dict[str, int]] = {}
    for field, _ in HEADER_FIELDS:
        field_stats[field] = {"correct": 0, "total": 0}
    for field, _ in ITEM_FIELDS:
        field_stats[f"line_item.{field}"] = {"correct": 0, "total": 0}
    group_stats: dict[str, dict[str, int]] = {}

    failures: list[dict[str, Any]] = []
    representation_differences: list[dict[str, Any]] = []
    per_invoice: list[dict[str, Any]] = []

    for invoice_id in sorted(ground_truth):
        ground = ground_truth[invoice_id]
        expected_fields = ground.get("expected") or {}
        record = by_id.get(invoice_id)
        extracted_fields: dict[str, Any] = {}
        if record and record.get("status") == "ok" and isinstance(record.get("extracted"), dict):
            extracted_fields = record["extracted"]

        # (reported field path, aggregate stat key, comparison kind, expected, actual)
        checks: list[tuple[str, str, str, Any, Any]] = []
        for field, kind in HEADER_FIELDS:
            checks.append(
                (field, field, kind, expected_fields.get(field), extracted_fields.get(field))
            )

        expected_items = expected_fields.get("line_items") or []
        actual_items = extracted_fields.get("line_items") or []
        if not isinstance(expected_items, list):
            expected_items = []
        if not isinstance(actual_items, list):
            actual_items = []
        for index in range(max(len(expected_items), len(actual_items))):
            expected_item = (
                expected_items[index]
                if index < len(expected_items) and isinstance(expected_items[index], dict)
                else {}
            )
            actual_item = (
                actual_items[index]
                if index < len(actual_items) and isinstance(actual_items[index], dict)
                else {}
            )
            for field, kind in ITEM_FIELDS:
                checks.append(
                    (
                        f"line_items[{index}].{field}",
                        f"line_item.{field}",
                        kind,
                        expected_item.get(field),
                        actual_item.get(field),
                    )
                )

        invoice_correct = 0
        invoice_total = 0
        for field_path, stat_key, kind, expected, actual in checks:
            match = compare_value(kind, expected, actual)
            field_stats[stat_key]["total"] += 1
            invoice_total += 1
            if match:
                field_stats[stat_key]["correct"] += 1
                invoice_correct += 1
                if representation_differs(kind, expected, actual):
                    representation_differences.append(
                        {
                            "invoice_id": invoice_id,
                            "field": field_path,
                            "ground_truth": expected,
                            "extracted": actual,
                        }
                    )
            else:
                failures.append(
                    {
                        "invoice_id": invoice_id,
                        "field": field_path,
                        "expected": expected,
                        "actual": actual,
                    }
                )

        tags = set(ground.get("difficulty_tags") or [])
        groups = []
        if "clean" in tags:
            groups.append("clean")
        if tags - {"clean", "low_quality_scan"}:
            groups.append("anomalous")
        if "low_quality_scan" in tags:
            groups.append("low_quality_scan")
        for group in groups:
            bucket = group_stats.setdefault(group, {"invoices": 0, "correct": 0, "total": 0})
            bucket["invoices"] += 1
            bucket["correct"] += invoice_correct
            bucket["total"] += invoice_total

        per_invoice.append(
            {
                "invoice_id": invoice_id,
                "checks": invoice_total,
                "correct": invoice_correct,
                "accuracy": round(invoice_correct / invoice_total, 4) if invoice_total else 0.0,
            }
        )

    total_checks = sum(stat["total"] for stat in field_stats.values())
    correct_checks = sum(stat["correct"] for stat in field_stats.values())
    for stat in field_stats.values():
        stat["accuracy"] = round(stat["correct"] / stat["total"], 4) if stat["total"] else 0.0
    for bucket in group_stats.values():
        bucket["accuracy"] = round(bucket["correct"] / bucket["total"], 4) if bucket["total"] else 0.0

    models = sorted(
        {
            str(record.get("model"))
            for record in predictions
            if isinstance(record, dict) and record.get("model")
        }
    )

    return {
        "samples": len(ground_truth),
        "checks": total_checks,
        "correct": correct_checks,
        "accuracy": round(correct_checks / total_checks, 4) if total_checks else 0.0,
        "models": models,
        "fields": field_stats,
        "groups": group_stats,
        "failures": failures,
        "representation_differences": representation_differences,
        "per_invoice": per_invoice,
    }


def _format_accuracy(value: float) -> str:
    return f"{value * 100:.1f}%"


def _display_path(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(PROJECT_ROOT))
    except ValueError:
        return str(path)


def render_markdown(
    result: dict[str, Any],
    *,
    source_report: str,
    ground_truth_dir: str,
) -> str:
    lines: list[str] = []
    lines.append("# Invoice extraction — field-level accuracy (Day 4)")
    lines.append("")
    lines.append(f"- Predictions: `{source_report}`")
    lines.append(f"- Ground truth: `{ground_truth_dir}` (`{result['samples']}` invoices)")
    lines.append(f"- Model: {', '.join(result['models']) or 'unknown'}")
    lines.append("- Dataset: 20 synthetic invoices (development set). These numbers are **not** a claim of production accuracy on real client invoices.")
    lines.append("")
    lines.append("## Summary")
    lines.append("")
    lines.append("| Metric | Value |")
    lines.append("|---|---:|")
    lines.append(f"| Invoices evaluated | {result['samples']} |")
    lines.append(f"| Field checks | {result['checks']} |")
    lines.append(f"| Correct | {result['correct']} |")
    lines.append(f"| Failed | {len(result['failures'])} |")
    lines.append(f"| Overall field accuracy | {_format_accuracy(result['accuracy'])} |")
    lines.append("")
    lines.append("## Scoring rules")
    lines.append("")
    lines.append("- Text fields: trimmed and internal whitespace collapsed; compared case-sensitively.")
    lines.append("- Dates: parsed and compared as ISO dates (`18 November 2026` == `2026-11-18`).")
    lines.append("- Currency: trimmed, compared case-insensitively (`gbp` == `GBP`).")
    lines.append("- Amounts, quantities and tax rates: compared as `Decimal` values, so `210.0000` == `210.00` and `£1,050.00` == `1050.00`.")
    lines.append("- Missing/empty values: a null or blank expected value matches a null or blank actual value.")
    lines.append("- Line items: compared row by row in printed order; description, quantity, unit price and tax rate are scored separately. A missing or extra row counts every field in that row as failed.")
    lines.append("")
    lines.append("## Header and amount fields")
    lines.append("")
    lines.append("| Field | Correct | Total | Accuracy |")
    lines.append("|---|---:|---:|---:|")
    for field, _ in HEADER_FIELDS:
        stat = result["fields"][field]
        lines.append(
            f"| `{field}` | {stat['correct']} | {stat['total']} | {_format_accuracy(stat['accuracy'])} |"
        )
    lines.append("")
    lines.append("## Line-item fields")
    lines.append("")
    lines.append("| Field | Correct | Total | Accuracy |")
    lines.append("|---|---:|---:|---:|")
    for field, _ in ITEM_FIELDS:
        stat = result["fields"][f"line_item.{field}"]
        lines.append(
            f"| `{field}` | {stat['correct']} | {stat['total']} | {_format_accuracy(stat['accuracy'])} |"
        )
    lines.append("")
    lines.append("## Accuracy by invoice group")
    lines.append("")
    lines.append("| Group | Invoices | Correct | Total | Accuracy |")
    lines.append("|---|---:|---:|---:|---:|")
    group_order = ("clean", "anomalous", "low_quality_scan")
    for group in group_order:
        if group not in result["groups"]:
            continue
        stat = result["groups"][group]
        lines.append(
            f"| {group} | {stat['invoices']} | {stat['correct']} | {stat['total']} | {_format_accuracy(stat['accuracy'])} |"
        )
    lines.append("")
    lines.append("Groups overlap: the low-quality scan invoice (`INV-2026-0120`) is also tagged `clean`. Accuracy is over all field checks for invoices in the group.")
    lines.append("")
    lines.append("## Failures")
    lines.append("")
    if not result["failures"]:
        lines.append("No field-level failures: every field check matched the ground truth. The machine-readable failure list in `reports/day04_failures.json` is empty.")
    else:
        lines.append("| Invoice | Field | Expected | Actual |")
        lines.append("|---|---|---|---|")
        for failure in result["failures"]:
            expected = json.dumps(failure["expected"], ensure_ascii=False)
            actual = json.dumps(failure["actual"], ensure_ascii=False)
            lines.append(
                f"| `{failure['invoice_id']}` | `{failure['field']}` | `{expected}` | `{actual}` |"
            )
    lines.append("")
    lines.append("## Representation differences (not failures)")
    lines.append("")
    differences = result["representation_differences"]
    if not differences:
        lines.append("None: every correct value was also written identically to the ground truth.")
    else:
        lines.append(
            f"{len(differences)} correct values were written in a different string form than the ground truth "
            "(for example trailing zeros on amounts). They count as correct under the numeric scoring rule and are listed in `reports/day04_failures.json` under `representation_differences`."
        )
        lines.append("")
        lines.append("| Invoice | Field | Ground truth | Extracted |")
        lines.append("|---|---|---|---|")
        for difference in differences[:10]:
            lines.append(
                f"| `{difference['invoice_id']}` | `{difference['field']}` | "
                f"`{difference['ground_truth']}` | `{difference['extracted']}` |"
            )
        if len(differences) > 10:
            lines.append("")
            lines.append(f"…and {len(differences) - 10} more in `reports/day04_failures.json`.")
    lines.append("")
    lines.append("## Reproduce")
    lines.append("")
    lines.append("```bash")
    lines.append(".venv/bin/python scripts/run_extraction.py      # regenerate predictions (needs Tesseract + DEEPSEEK_API_KEY)")
    lines.append(".venv/bin/python scripts/evaluate_extraction.py # compare against data/ground_truth/*.json")
    lines.append(".venv/bin/python -m pytest -q                   # tests, no network or API key needed")
    lines.append("```")
    lines.append("")
    lines.append("See `docs/eval.md` for the full evaluation protocol and caveats.")
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--predictions",
        default=str(PROJECT_ROOT / "reports" / "day03_extraction.json"),
        help="Batch extraction report (default: reports/day03_extraction.json).",
    )
    parser.add_argument(
        "--ground-truth",
        default=str(PROJECT_ROOT / "data" / "ground_truth"),
        help="Ground-truth directory (default: data/ground_truth).",
    )
    parser.add_argument(
        "--report",
        default=str(PROJECT_ROOT / "reports" / "day04_accuracy.md"),
        help="Output Markdown report (default: reports/day04_accuracy.md).",
    )
    parser.add_argument(
        "--failures",
        default=str(PROJECT_ROOT / "reports" / "day04_failures.json"),
        help="Output failure JSON (default: reports/day04_failures.json).",
    )
    args = parser.parse_args(argv)

    predictions_path = Path(args.predictions)
    ground_truth_path = Path(args.ground_truth)
    report_path = Path(args.report)
    failures_path = Path(args.failures)

    try:
        predictions = load_predictions(predictions_path)
        ground_truth = load_ground_truth(ground_truth_path)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"Evaluation could not start: {exc}", file=sys.stderr)
        return 1

    result = evaluate(predictions, ground_truth)
    source_report = _display_path(predictions_path)
    ground_truth_dir = _display_path(ground_truth_path)

    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        render_markdown(result, source_report=source_report, ground_truth_dir=ground_truth_dir),
        encoding="utf-8",
    )

    failures_payload = {
        "source_report": source_report,
        "ground_truth_dir": ground_truth_dir,
        "samples": result["samples"],
        "checks": result["checks"],
        "correct": result["correct"],
        "accuracy": result["accuracy"],
        "field_accuracy": result["fields"],
        "groups": result["groups"],
        "failures": result["failures"],
        "representation_differences": result["representation_differences"],
    }
    failures_path.parent.mkdir(parents=True, exist_ok=True)
    failures_path.write_text(
        json.dumps(failures_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    print(f"Samples evaluated: {result['samples']}")
    print(f"Field checks: {result['checks']} (correct {result['correct']}, failed {len(result['failures'])})")
    print(f"Overall field accuracy: {_format_accuracy(result['accuracy'])}")
    print(f"Wrote report: {_display_path(report_path)}")
    print(f"Wrote failures: {_display_path(failures_path)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
