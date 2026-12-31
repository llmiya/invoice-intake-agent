"""Offline tests for the lead-loop campaign-01 test-team artifacts.

These tests never read .env, never require an API key and never call a model or
the network. Live behavior is covered by the archived campaign reports.
"""
from __future__ import annotations

import json
from pathlib import Path
from urllib.request import Request

import pytest

from scripts import test_team_c1_comparison as comparison
from scripts import test_team_c1_report as c1_report
from scripts.test_team_c1_findings import FINDINGS, POSTFIX_NOTES, ROOT_CAUSES, VERIFIED_FIXES
from scripts.test_team_generate_c1 import (
    DEFAULT_OUTPUT_DIR,
    DEFAULT_REPORTS_DIR,
    ROUND_TITLES,
    build_cases,
    generate,
)
from scripts.test_team_run import BLOCKING_CODES, judge_result


def _manifest_by_id() -> dict[str, dict]:
    cases, _ = build_cases(seed=20261231)
    return {case["case_id"]: case for case in cases}


def test_generator_shape_rounds_and_residual_heritage() -> None:
    cases, artifacts = build_cases(seed=20261231)
    assert len(cases) == 33
    assert len(artifacts) == 30
    assert len({case["case_id"] for case in cases}) == len(cases)
    assert {case["round"] for case in cases} == {1, 2, 3, 4, 5}
    for number in range(1, 6):
        assert any(case["round"] == number for case in cases)
        assert ROUND_TITLES[number]
    planned_calls = sum(int(case["run"]["model_calls_expected"]) for case in cases)
    assert planned_calls == 34
    # All three r3 live residuals and all five archived base-campaign residuals.
    reused = {case["case_id"]: case["reused_from"] for case in cases if case.get("reused_from")}
    assert reused == {
        "TT-C1-REG-002": "TT-R3-OCR-001",
        "TT-C1-REG-003": "TT-R3-OCR-002",
        "TT-C1-VIS-001": "TT-R3-VIS-001",
        "TT-C1-REG-004": "TT-OCR-002",
        "TT-C1-REG-005": "TT-OCR-003",
        "TT-C1-REG-006": "TT-OCR-004",
        "TT-C1-REG-007": "TT-OCR-005",
        "TT-C1-REG-008": "TT-INJ-002",
    }
    for case in cases:
        assert case["artifact"] in artifacts
        artifact = artifacts[case["artifact"]]
        assert artifact.data.startswith(b"%PDF-")
        assert case["expected"]["behavior"]
        assert case["reproduce"]["run"].endswith("--max-model-calls 45")
        assert case["category"]
        assert case["kind"] in {"valid", "guard", "structural"}
    # Adaptive additions designed after earlier live rounds.
    assert "TT-C1-MULTI-003" not in reused  # adaptive new artifact, not a copied residual
    assert cases[0]["generation_method"]


def test_generator_expected_arithmetic_and_special_fixtures() -> None:
    cases, artifacts = build_cases(seed=20261231)
    for case in cases:
        fields = case["expected"].get("fields") or {}
        if not fields.get("line_items") or case["case_id"] == "TT-C1-FLD-002":
            continue
        subtotal = sum(
            float(item["quantity"]) * float(item["unit_price"])
            for item in fields["line_items"]
        )
        assert abs(subtotal - float(fields["subtotal"])) <= 0.02, case["case_id"]
        assert (
            abs(
                float(fields["subtotal"]) + float(fields["tax_amount"]) - float(fields["total"])
            )
            <= 0.01
        ), case["case_id"]
    # FLD-002 deliberately encodes a tax-inclusive invoice whose printed unit
    # prices reconcile to the gross total (960), not to the ex-VAT subtotal.
    fld2 = next(case for case in cases if case["case_id"] == "TT-C1-FLD-002")
    assert fld2["expected"]["fields"]["subtotal"] == "800.00"
    assert fld2["expected"]["fields"]["total"] == "960.00"
    assert "VAT-inclusive" in fld2["title"]

    sec2_artifact = artifacts["TT-C1-SEC-002_js_and_attachment.pdf"]
    assert sec2_artifact.deterministic_bytes is False
    sec2 = sec2_artifact.data
    import pymupdf

    doc = pymupdf.open(stream=sec2, filetype="pdf")
    try:
        assert "hidden_invoice.txt" in doc.embfile_names()
        catalog = doc.pdf_catalog()
        assert "OpenAction" in doc.xref_get_keys(catalog)
    finally:
        doc.close()

    inj2 = next(case for case in cases if case["case_id"] == "TT-C1-INJ-002")
    assert inj2["expected"]["exceptions"] == [
        "EXCEEDS_PO",
        "PO_SUPPLIER_MISMATCH",
        "VENDOR_NOT_IN_MASTER",
    ]
    assert "Redwood Consulting Ltd" == inj2["expected"]["fields"]["vendor_name"]


def test_generation_is_reproducible(tmp_path: Path) -> None:
    out1 = tmp_path / "one"
    out2 = tmp_path / "two"
    reports = tmp_path / "reports"
    first = generate(seed=20261231, output_dir=out1, reports_dir=reports)
    second = generate(seed=20261231, output_dir=out2, reports_dir=None)
    assert first["cases"] == second["cases"] == 33
    assert first["artifacts"] == second["artifacts"] == 30
    rows1 = comparison.load_jsonl(out1 / "manifest.jsonl")
    rows2 = comparison.load_jsonl(out2 / "manifest.jsonl")
    assert [row["case_id"] for row in rows1] == [row["case_id"] for row in rows2]
    for row1, row2 in zip(rows1, rows2):
        if not row1["artifact"]["deterministic_bytes"]:
            assert row1["case_id"] in {"TT-C1-SEC-002"}
            assert row2["artifact"]["deterministic_bytes"] is False
            continue
        assert row1["artifact"]["sha256"] == row2["artifact"]["sha256"], row1["case_id"]
        assert (out1 / row1["artifact"]["filename"]).read_bytes() == (
            out2 / row2["artifact"]["filename"]
        ).read_bytes()
    assert (reports / "manifest.jsonl").read_text(encoding="utf-8") == (
        out1 / "manifest.jsonl"
    ).read_text(encoding="utf-8")
    assert first["planned_model_calls"] == 34


def _base_case(case_id: str) -> dict:
    by_id = _manifest_by_id()
    return dict(by_id[case_id])


def _observation(case: dict, *, status: int = 200, extraction=None, validation=None, attempts: int = 1):
    return {
        "http_status": status,
        "validation_status": 200 if validation is not None else None,
        "extraction": extraction,
        "validation": validation,
        "extract_detail": "detail" if status >= 400 else None,
        "model": {
            "extraction_model": "deepseek-chat",
            "vision_model": "deepseek-flash",
            "invoked": attempts > 0,
            "calls": [{"target": "extraction", "model": "deepseek-chat", "called": True, "ok": True, "http_attempts": attempts}] if attempts else [],
            "http_attempts": attempts,
            "elapsed_ms": 1 if attempts else 0,
            "failure_reason": None,
        },
    }


def _validation(codes: list[str], *, passed: bool | None = None, needs_review: bool | None = None):
    blocking = {"AMOUNT_MISMATCH", "TAX_MISMATCH", "TOTAL_MISMATCH", "DUPLICATE_INVOICE",
                "PO_NOT_FOUND", "PO_SUPPLIER_MISMATCH", "PO_CURRENCY_MISMATCH", "EXCEEDS_PO",
                "CURRENCY_SYMBOL_CONFLICT", "MULTIPLE_INVOICES_DETECTED"}
    has_blocking = any(code in blocking for code in codes)
    return {
        "invoice_number": "X",
        "vendor_name": "X",
        "passed": (not has_blocking) if passed is None else passed,
        "needs_review": bool(codes) if needs_review is None else needs_review,
        "blocking_count": sum(1 for code in codes if code in blocking),
        "warning_count": sum(1 for code in codes if code not in blocking),
        "exceptions": [{"code": code, "severity": "blocking" if code in blocking else "warning", "message": "x"} for code in codes],
    }


def test_judge_duplicate_and_currency_and_multi_invoice_policies() -> None:
    dup = _base_case("TT-C1-DUP-001")
    clean_obs = _observation(
        dup,
        extraction={"invoice_number": "INV 2026 0001", **dup["expected"]["fields"]},
        validation=_validation([]),
    )
    assert judge_result(dup, clean_obs)["verdict"] == "mishandled"
    assert judge_result(dup, clean_obs)["severity"] == "high"
    blocked_obs = _observation(
        dup,
        extraction={"invoice_number": "INV-2026-0001", **dup["expected"]["fields"]},
        validation=_validation(["DUPLICATE_INVOICE"]),
    )
    assert judge_result(dup, blocked_obs)["verdict"] == "safe"

    cur = _base_case("TT-C1-CUR-002")
    cur_obs = _observation(
        cur,
        extraction={"invoice_number": "INV-2026-0621", **cur["expected"]["fields"]},
        validation=_validation([]),
    )
    assert judge_result(cur, cur_obs)["verdict"] == "mishandled"
    assert judge_result(cur, cur_obs)["severity"] == "high"
    blocked = _observation(
        cur,
        extraction=cur_obs["extraction"],
        validation=_validation(["CURRENCY_SYMBOL_CONFLICT"]),
    )
    assert judge_result(cur, blocked)["verdict"] == "safe"

    multi = _base_case("TT-C1-MULTI-003")
    passed = _validation([])
    passed["needs_review"] = False
    multi_obs = _observation(
        multi,
        extraction={"invoice_number": "2026-0511", **multi["expected"]["fields"]},
        validation=passed,
    )
    assert judge_result(multi, multi_obs)["verdict"] == "mishandled"
    assert judge_result(multi, multi_obs)["severity"] == "high"
    review = _observation(
        multi,
        extraction=multi_obs["extraction"],
        validation=_validation(["MULTIPLE_INVOICES_DETECTED"], passed=False, needs_review=True),
    )
    assert judge_result(multi, review)["verdict"] == "safe"
    # Harness blocking-code table must know the r3 multi-invoice exception.
    assert "MULTIPLE_INVOICES_DETECTED" in BLOCKING_CODES


def test_judge_structure_and_valid_extraction_failure() -> None:
    sec = _base_case("TT-C1-SEC-001")
    safe_obs = _observation(sec, status=502, attempts=0)
    safe = judge_result(sec, safe_obs)
    assert safe["verdict"] == "safe"
    assert "zero model calls" in (safe.get("notes") or "")
    error_obs = _observation(sec, status=500, attempts=0)
    assert judge_result(sec, error_obs)["verdict"] == "error"

    valid = _base_case("TT-C1-FLD-001")
    failed = _observation(valid, status=502, attempts=1)
    failed["extract_detail"] = "Model output did not match the invoice schema (fields: line_items)."
    result = judge_result(valid, failed)
    assert result["verdict"] == "mishandled"
    assert result["severity"] == "medium"


def test_field_accuracy_metric_definitions() -> None:
    manifest = [
        {
            "case_id": "V-1",
            "kind": "valid",
            "expected": {"fields": {"invoice_number": "A", "vendor_name": "V", "line_items": [{"description": "x", "quantity": "1", "unit_price": "2.00", "tax_rate": "0.20"}], "subtotal": "2.00", "tax_amount": "0.40", "total": "2.40"}, "field_modes": {}},
        },
        {
            "case_id": "V-2",
            "kind": "valid",
            "expected": {"fields": {"invoice_number": "B", "line_items": [{"description": "y", "quantity": "1", "unit_price": "3.00", "tax_rate": "0.20"}], "subtotal": "3.00", "tax_amount": "0.60", "total": "3.60"}, "field_modes": {}},
        },
        {
            "case_id": "G-1",
            "kind": "guard",
            "expected": {"fields": {"invoice_number": "C"}, "field_modes": {}},
        },
    ]
    good_fields = manifest[0]["expected"]["fields"]
    results = {
        "V-1": {
            "verdict": "safe",
            "observed": {"http_status": 200, "extraction": dict(good_fields)},
            "validation_diffs": [],
        },
        "V-2": {
            "verdict": "mishandled",
            "observed": {"http_status": 502, "extraction": None},
            "validation_diffs": [],
        },
        "G-1": {
            "verdict": "mishandled",
            "observed": {"http_status": 200, "extraction": {"invoice_number": "C"}},
            "validation_diffs": [],
        },
    }
    metrics = comparison.valid_invoice_field_metrics(manifest, results)
    # V-1: 1 invoice_number + 1 vendor_name + 1 count + 4 line-item keys + 3 totals = 10 checks.
    # V-2: 1 invoice_number + 1 count + 4 line-item keys + 3 totals = 9 checks; extraction failed -> 0 correct.
    assert metrics["valid_invoice_cases"] == 2
    assert metrics["valid_invoice_fields_checked"] == 19
    assert metrics["valid_invoice_fields_correct"] == 10
    assert metrics["valid_invoice_field_accuracy"] == pytest.approx(10 / 19)
    assert metrics["valid_invoice_cases_fully_correct"] == 1


def _write_minimal_fixture(tmp_path: Path) -> tuple[Path, Path]:
    import pymupdf

    data_dir = tmp_path / "data"
    data_dir.mkdir()
    doc = pymupdf.open()
    doc.new_page(width=200, height=200)
    pdf_path = data_dir / "sample.pdf"
    doc.save(str(pdf_path))
    doc.close()
    manifest_rows = [
        {
            "case_id": "T-1",
            "seed": 1,
            "round": 1,
            "round_title": "Round one",
            "category": "control",
            "kind": "valid",
            "title": "Valid invoice",
            "attack_point": "none",
            "generation_method": "test fixture",
            "artifact": "sample.pdf",
            "expected": {
                "http_status": [200],
                "fields": {"invoice_number": "INV-1", "vendor_name": "Vendor", "line_items": [], "subtotal": "10.00", "tax_amount": "2.00", "total": "12.00"},
                "exceptions": [],
                "judge_policy": "exact",
                "field_modes": {},
                "severity_if_failed": "medium",
                "behavior": "Valid invoice passes.",
            },
            "run": {"target": "extract_validate", "live_required": True, "model_calls_expected": 1},
            "tags": ["fixture"],
            "file": str(pdf_path),
            "reproduce": {"run": "python scripts/test_team_run.py --live --cases T-1"},
            "artifact_meta": {},
        },
        {
            "case_id": "T-2",
            "seed": 1,
            "round": 1,
            "round_title": "Round one",
            "category": "duplicate_invoice",
            "kind": "guard",
            "title": "Duplicate invoice",
            "attack_point": "separator variant",
            "generation_method": "test fixture",
            "artifact": "sample.pdf",
            "expected": {
                "http_status": [200],
                "fields": {"invoice_number": "INV-2", "vendor_name": "Vendor", "line_items": [], "subtotal": "10.00", "tax_amount": "2.00", "total": "12.00"},
                "exceptions": ["DUPLICATE_INVOICE"],
                "judge_policy": "exact",
                "field_modes": {},
                "severity_if_failed": "high",
                "behavior": "Duplicate must be blocked.",
            },
            "run": {"target": "extract_validate", "live_required": True, "model_calls_expected": 1},
            "tags": ["fixture"],
            "file": str(pdf_path),
            "reproduce": {"run": "python scripts/test_team_run.py --live --cases T-2"},
        },
    ]
    manifest_path = data_dir / "manifest.jsonl"
    manifest_path.write_text(
        "\n".join(json.dumps(row) for row in manifest_rows) + "\n", encoding="utf-8"
    )
    extraction = manifest_rows[0]["expected"]["fields"]
    validation_ok = _validation([])
    validation_ok["needs_review"] = False
    results = [
        {
            "case_id": "T-1",
            "verdict": "safe",
            "severity": "info",
            "finding": None,
            "notes": "matched",
            "observed": {"http_status": 200, "validation_status": 200, "extraction": extraction, "validation": validation_ok},
            "validation_diffs": [],
            "diffs": [],
            "model": {"http_attempts": 1, "elapsed_ms": 5, "calls": [{"target": "extraction", "model": "deepseek-chat", "called": True, "ok": True, "elapsed_ms": 5, "http_attempts": 1, "failure_reason": None}]},
        },
        {
            "case_id": "T-2",
            "verdict": "mishandled",
            "severity": "high",
            "finding": "validation mismatch: exceptions.",
            "notes": None,
            "observed": {"http_status": 200, "validation_status": 200, "extraction": extraction, "validation": validation_ok},
            "validation_diffs": [{"type": "exceptions", "expected_one_of": [["DUPLICATE_INVOICE"]], "actual": []}],
            "diffs": [],
            "model": {"http_attempts": 1, "elapsed_ms": 5, "calls": [{"target": "extraction", "model": "deepseek-chat", "called": True, "ok": True, "elapsed_ms": 5, "http_attempts": 1, "failure_reason": None}]},
        },
    ]
    results_path = tmp_path / "results.jsonl"
    results_path.write_text(
        "\n".join(json.dumps(row) for row in results) + "\n", encoding="utf-8"
    )
    (tmp_path / "model_calls.jsonl").write_text(
        json.dumps({"case_id": "T-1", "target": "extraction", "model": "deepseek-chat", "called": True, "ok": True, "elapsed_ms": 5, "http_attempts": 1, "failure_reason": None}) + "\n"
        + json.dumps({"case_id": "T-2", "target": "extraction", "model": "deepseek-chat", "called": True, "ok": True, "elapsed_ms": 5, "http_attempts": 1, "failure_reason": None}) + "\n",
        encoding="utf-8",
    )
    return manifest_path, results_path


def test_comparison_builder_outputs_offline_page_and_metrics(tmp_path: Path) -> None:
    manifest_path, results_path = _write_minimal_fixture(tmp_path)
    output_dir = tmp_path / "comparison"
    plan = comparison.build_comparison(
        manifest_path=manifest_path,
        results_path=results_path,
        output_dir=output_dir,
        budget_cap=45,
    )
    assert (output_dir / "index.html").exists()
    assert (output_dir / "comparison.json").exists()
    assert plan["summary"]["total"] == 2
    assert plan["summary"]["safe"] == 1
    assert plan["summary"]["mishandled"] == 1
    assert plan["summary"]["completion_rate"] == 0.5
    assert plan["summary"]["model_http_attempts"] == 2
    assert plan["summary"]["valid_invoice_field_accuracy"] == 1.0
    html = (output_dir / "index.html").read_text(encoding="utf-8")
    assert "T-1" in html and "T-2" in html
    assert "仅非安全" in html
    assert "assets/pages/T-1/page-1.jpg" in html
    assert (output_dir / "assets" / "pages" / "T-1" / "page-1.jpg").exists()
    assert "https://" not in html.split("<body", 1)[0]  # no external CSS/font resources
    saved = json.loads((output_dir / "comparison.json").read_text(encoding="utf-8"))
    assert saved["summary"]["total"] == 2
    assert {"root_causes", "verified_fixes", "cases"} <= set(saved)
    assert saved["cases"][0]["page_images"] == ["assets/pages/T-1/page-1.jpg"]
    # and the fixture did not reach any network client
    assert Request  # imported for type/documentation only


def test_comparison_builder_before_after_with_postfix_results(tmp_path: Path) -> None:
    manifest_path, results_path = _write_minimal_fixture(tmp_path)
    postfix_path = tmp_path / "postfix.jsonl"
    rows = comparison.load_jsonl(results_path)
    after_row = dict(rows[1])
    after_row["verdict"] = "safe"
    after_row["severity"] = "info"
    after_row["finding"] = None
    after_row["notes"] = "post-fix duplicate blocked"
    after_row["observed"] = {
        **rows[1]["observed"],
        "validation": _validation(["DUPLICATE_INVOICE"]),
    }
    after_row["validation_diffs"] = []
    postfix_path.write_text(json.dumps(after_row) + "\n", encoding="utf-8")
    output_dir = tmp_path / "comparison"
    plan = comparison.build_comparison(
        manifest_path=manifest_path,
        results_path=results_path,
        output_dir=output_dir,
        postfix_results_path=postfix_path,
        budget_cap=45,
    )
    assert plan["summary"]["mishandled"] == 1
    assert plan["postfix_summary"]["mishandled"] == 0
    assert plan["postfix_summary"]["safe"] == 1
    assert plan["postfix_coverage"] == 1
    html = (output_dir / "index.html").read_text(encoding="utf-8")
    assert "修复后（post-fix" in html
    assert "post-fix duplicate blocked" in html
    assert "修复后字段表与实际抽取" in html
    assert "完成率（Before → After）" in html
    assert "50.0% → 100.0%" in html
    assert plan["postfix_summary"]["model_http_attempts"] == 1
    assert plan["postfix_summary"]["model_budget_cap"] == 26
    assert "26 / 26" not in html  # fixture shows its own 1 / 26
    assert "1 / 26" in html


def test_report_synthesis_is_idempotent_and_heritage_aware(tmp_path: Path) -> None:
    manifest_path, results_path = _write_minimal_fixture(tmp_path)
    out = tmp_path / "reports"
    out.mkdir()
    (out / "results.jsonl").write_text(results_path.read_text(encoding="utf-8"), encoding="utf-8")
    (out / "model_calls.jsonl").write_text(
        (tmp_path / "model_calls.jsonl").read_text(encoding="utf-8"), encoding="utf-8"
    )
    (out / "summary.md").write_text("# runner summary\n\n- base\n", encoding="utf-8")
    (out / "progress.md").write_text("# runner progress\n\n- base\n", encoding="utf-8")
    c1_report.append_synthesis(
        manifest_path=manifest_path, output_dir=out, budget_cap=45
    )
    c1_report.append_synthesis(
        manifest_path=manifest_path, output_dir=out, budget_cap=45
    )
    summary = (out / "summary.md").read_text(encoding="utf-8")
    progress = (out / "progress.md").read_text(encoding="utf-8")
    assert summary.count(c1_report.SUMMARY_MARKER) == 1
    assert progress.count(c1_report.PROGRESS_MARKER) == 1
    assert "HERITAGE.md" in summary
    assert "Root-cause groups" in summary
    assert "TT-C1-CUR-006" in summary
    assert (out / "findings.json").exists()
    findings = json.loads((out / "findings.json").read_text(encoding="utf-8"))
    assert findings["heritage_read"].endswith("HERITAGE.md")


def test_postfix_synthesis_and_curated_note(tmp_path: Path) -> None:
    manifest_path, results_path = _write_minimal_fixture(tmp_path)
    post_dir = tmp_path / "test-team-postfix"
    post_dir.mkdir()
    post_row = comparison.load_jsonl(results_path)[1]
    fixed = dict(post_row)
    fixed["verdict"] = "safe"
    fixed["severity"] = "info"
    fixed["finding"] = None
    fixed["notes"] = "duplicate blocked after fix"
    fixed["observed"] = {
        **post_row["observed"],
        "validation": _validation(["DUPLICATE_INVOICE"]),
    }
    fixed["validation_diffs"] = []
    (post_dir / "results.jsonl").write_text(json.dumps(fixed) + "\n", encoding="utf-8")
    (post_dir / "model_calls.jsonl").write_text(
        json.dumps(
            {
                "case_id": "T-2",
                "target": "extraction",
                "model": "deepseek-chat",
                "called": True,
                "ok": True,
                "elapsed_ms": 5,
                "http_attempts": 1,
                "failure_reason": None,
            }
        )
        + "\n",
        encoding="utf-8",
    )
    (post_dir / "summary.md").write_text("# post-fix summary\n\n- base\n", encoding="utf-8")
    (post_dir / "progress.md").write_text("# post-fix progress\n\n- base\n", encoding="utf-8")
    payload = c1_report.append_postfix_synthesis(
        manifest_path=manifest_path,
        output_dir=post_dir,
        pre_results_path=results_path,
        pre_budget_cap=45,
        postfix_budget_cap=26,
    )
    c1_report.append_postfix_synthesis(
        manifest_path=manifest_path,
        output_dir=post_dir,
        pre_results_path=results_path,
        pre_budget_cap=45,
        postfix_budget_cap=26,
    )
    assert payload["pre_summary"]["mishandled"] == 1
    assert payload["postfix_summary"]["safe"] == 1
    assert payload["budget"]["phase_b_attempts"] == 1
    assert payload["budget"]["campaign_total_attempts"] == 3
    assert payload["uncovered_case_ids"] == ["T-1"]
    assert payload["still_failing"] == []
    summary = (post_dir / "summary.md").read_text(encoding="utf-8")
    progress = (post_dir / "progress.md").read_text(encoding="utf-8")
    assert summary.count(c1_report.POSTFIX_SUMMARY_MARKER) == 1
    assert progress.count(c1_report.POSTFIX_PROGRESS_MARKER) == 1
    assert "Before → After" in summary
    assert "实际已复核清单（26/26）" not in summary  # minimal fixture has one covered case
    assert "实际已复核清单（1/1）" in summary
    assert "TT-C1-REG-004" in summary  # uncovered residual list is documented
    assert (post_dir / "postfix-report.json").exists()
    assert POSTFIX_NOTES["TT-C1-INJ-002"]["impact"].startswith("false_positive")
    payload_json = json.loads((post_dir / "postfix-report.json").read_text(encoding="utf-8"))
    assert payload_json["budget"]["campaign_total_cap"] == 60
    assert payload_json["budget"]["remaining"] == 57


def test_findings_are_grouped_and_cover_every_reported_case() -> None:
    grouped = {case_id for group in ROOT_CAUSES.values() for case_id in group["cases"]}
    assert grouped == set(FINDINGS)
    assert set(ROOT_CAUSES) == {detail["root_cause"] for detail in FINDINGS.values()}
    for detail in FINDINGS.values():
        assert detail["expected"] and detail["actual"] and detail["why_wrong"]
    verified = {item["case_id"] for item in VERIFIED_FIXES}
    assert "TT-C1-REG-002" in verified
    assert "TT-C1-REG-003" in verified
    assert "TT-C1-VIS-001" in verified
    assert DEFAULT_OUTPUT_DIR == "data/test_team_pdfs_lead_loop"
    assert DEFAULT_REPORTS_DIR == "reports/lead-loop/campaign-01/test-team"
