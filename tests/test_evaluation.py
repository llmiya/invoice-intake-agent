from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location(
    "evaluate_extraction", ROOT / "scripts" / "evaluate_extraction.py"
)
ev = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ev)

EXPECTED = {
    "invoice_number": "INV-2026-0101",
    "vendor_name": "Northbridge Office Supplies Ltd",
    "vendor_address": "18 Copper Street, Manchester M1 2AB, United Kingdom",
    "customer_name": "Meridian Retail Ltd",
    "invoice_date": "2026-11-18",
    "due_date": "2026-12-18",
    "currency": "GBP",
    "po_number": "PO-2026-001",
    "line_items": [
        {"description": "Ergonomic office chair", "quantity": "2", "unit_price": "210.00", "tax_rate": "0.20"},
        {"description": "Monitor arm", "quantity": "2", "unit_price": "45.00", "tax_rate": "0.20"},
    ],
    "subtotal": "1050.00",
    "tax_amount": "210.0000",
    "total": "1260.0000",
}


def _ground_truth() -> dict:
    return {
        "INV-2026-0101": {
            "invoice_id": "INV-2026-0101",
            "expected": EXPECTED,
            "difficulty_tags": ["clean"],
        }
    }


def _prediction(extracted: dict | None = None, status: str = "ok") -> list[dict]:
    record = {"invoice_id": "INV-2026-0101", "status": status}
    if status == "ok":
        record["model"] = "deepseek-chat"
        record["extracted"] = extracted if extracted is not None else json.loads(json.dumps(EXPECTED))
    return [record]


def test_compare_value_uses_numeric_equality_not_formatting() -> None:
    assert ev.compare_value("money", "210.0000", "210.00") is True
    assert ev.compare_value("money", "£1,050.00", "1050") is True
    assert ev.compare_value("money", "1260.0000", "1260.01") is False
    assert ev.compare_value("number", "2", "2.0") is True
    assert ev.compare_value("rate", "0.20", "0.2") is True
    assert ev.compare_value("money", "1260.00", "not-a-number") is False


def test_compare_value_normalizes_dates_currency_and_optional_fields() -> None:
    assert ev.compare_value("date", "2026-11-18", "18 November 2026") is True
    assert ev.compare_value("date", "2026-11-18", "2026-11-19") is False
    assert ev.compare_value("currency", "GBP", "gbp") is True
    assert ev.compare_value("currency", "GBP", "EUR") is False
    assert ev.compare_value("text", None, "") is True
    assert ev.compare_value("text", None, "PO-2026-001") is False
    assert ev.compare_value("text", "Northbridge Office Supplies Ltd", " Northbridge  Office Supplies Ltd ") is True


def test_evaluate_reports_failures_with_invoice_id_expected_and_actual() -> None:
    extracted = json.loads(json.dumps(EXPECTED))
    extracted["vendor_name"] = "Wrong Vendor Ltd"
    extracted["total"] = "1200.00"
    extracted["line_items"][0]["quantity"] = "3"

    result = ev.evaluate(_prediction(extracted), _ground_truth())

    assert result["samples"] == 1
    assert result["checks"] == 11 + 2 * 4
    assert result["correct"] == result["checks"] - 3
    assert result["failures"] == [
        {
            "invoice_id": "INV-2026-0101",
            "field": "vendor_name",
            "expected": "Northbridge Office Supplies Ltd",
            "actual": "Wrong Vendor Ltd",
        },
        {"invoice_id": "INV-2026-0101", "field": "total", "expected": "1260.0000", "actual": "1200.00"},
        {"invoice_id": "INV-2026-0101", "field": "line_items[0].quantity", "expected": "2", "actual": "3"},
    ]
    assert result["fields"]["vendor_name"] == {"correct": 0, "total": 1, "accuracy": 0.0}
    assert result["fields"]["line_item.quantity"] == {"correct": 1, "total": 2, "accuracy": 0.5}
    assert result["groups"]["clean"]["invoices"] == 1

    markdown = ev.render_markdown(result, source_report="predictions.json", ground_truth_dir="gt")
    assert "`INV-2026-0101` | `vendor_name` | `\"Northbridge Office Supplies Ltd\"` | `\"Wrong Vendor Ltd\"`" in markdown


def test_missing_or_failed_extraction_record_counts_every_field_as_failed() -> None:
    for predictions in ([], _prediction(status="error")):
        result = ev.evaluate(predictions, _ground_truth())

        assert result["correct"] == 0
        assert result["failures"], "missing extraction must not silently pass"
        assert len(result["failures"]) == 11 + 2 * 4
        assert all(failure["actual"] is None for failure in result["failures"])
        assert any(
            failure["field"] == "line_items[0].description"
            and failure["expected"] == "Ergonomic office chair"
            for failure in result["failures"]
        )


def test_extra_line_item_row_counts_as_four_failures() -> None:
    extracted = json.loads(json.dumps(EXPECTED))
    extracted["line_items"].append(
        {"description": "Extra row", "quantity": "1", "unit_price": "10.00", "tax_rate": "0.20"}
    )

    result = ev.evaluate(_prediction(extracted), _ground_truth())

    extra = [failure for failure in result["failures"] if failure["field"].startswith("line_items[2].")]
    assert len(extra) == 4
    assert result["fields"]["line_item.description"]["total"] == 3
    assert result["fields"]["line_item.description"]["correct"] == 2


def test_representation_differences_are_listed_but_not_failures() -> None:
    extracted = json.loads(json.dumps(EXPECTED))
    extracted["tax_amount"] = "210.00"
    extracted["total"] = "1260.00"
    result = ev.evaluate(_prediction(extracted), _ground_truth())

    assert result["failures"] == []
    fields = {difference["field"] for difference in result["representation_differences"]}
    assert fields == {"tax_amount", "total"}


def test_main_writes_reports_for_repo_data(tmp_path: Path) -> None:
    report_path = tmp_path / "accuracy.md"
    failures_path = tmp_path / "failures.json"

    exit_code = ev.main(
        [
            "--predictions",
            str(ROOT / "reports" / "day03_extraction.json"),
            "--ground-truth",
            str(ROOT / "data" / "ground_truth"),
            "--report",
            str(report_path),
            "--failures",
            str(failures_path),
        ]
    )

    assert exit_code == 0
    markdown = report_path.read_text(encoding="utf-8")
    assert "| Invoices evaluated | 20 |" in markdown
    assert "| Field checks | 380 |" in markdown
    assert "| Overall field accuracy | 100.0% |" in markdown
    assert "No field-level failures" in markdown

    payload = json.loads(failures_path.read_text(encoding="utf-8"))
    assert payload["samples"] == 20
    assert payload["checks"] == 380
    assert payload["correct"] == 380
    assert payload["accuracy"] == 1.0
    assert payload["failures"] == []
    assert len(payload["representation_differences"]) == 34
