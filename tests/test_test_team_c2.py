"""Offline tests for the lead-loop campaign-02 test-team artifacts.

No .env read, no API key requirement, no model or network calls. Live behavior
is recorded under reports/lead-loop/campaign-02/test-team/.
"""
from __future__ import annotations

import json
from pathlib import Path

import pymupdf
import pytest

from scripts import test_team_c1_comparison as comparison
from scripts import test_team_c2_report as c2_report
from scripts.test_team_c2_comparison import build_campaign02_comparison
from scripts.test_team_c2_findings import FINDINGS, POSTFIX_NOTES, ROOT_CAUSES, VERIFIED_FIXES
from scripts.test_team_generate_c2 import ROUND_TITLES, build_cases, generate
from scripts.test_team_run import judge_result, run_suite


def _manifest_by_id() -> dict[str, dict]:
    cases, _ = build_cases(seed=20261231)
    return {case["case_id"]: case for case in cases}


def test_generator_shape_rounds_and_reused_residuals() -> None:
    cases, artifacts = build_cases(seed=20261231)
    assert len(cases) == 31
    assert len(artifacts) == 30
    assert len({case["case_id"] for case in cases}) == len(cases)
    assert {case["round"] for case in cases} == {1, 2, 3, 4, 5}
    for number in range(1, 6):
        assert any(case["round"] == number for case in cases)
        assert ROUND_TITLES[number]
    assert sum(int(case["run"]["model_calls_expected"]) for case in cases) == 29
    reused = {case["case_id"]: case["reused_from"] for case in cases if case.get("reused_from")}
    assert reused == {
        "TT-C2-REG-002": "TT-C1-REG-004",
        "TT-C2-REG-003": "TT-C1-REG-005",
        "TT-C2-REG-004": "TT-C1-REG-007",
        "TT-C2-REG-005": "TT-C1-REG-008",
    }
    for case in cases:
        assert case["artifact"] in artifacts
        artifact = artifacts[case["artifact"]]
        assert artifact.data.startswith(b"%PDF-")
        assert case["expected"]["behavior"]
        assert case["category"]
        assert case["kind"] in {"valid", "guard", "structural"}
        assert case["reproduce"]["run"].endswith("--max-model-calls 45")
    # Adaptive follow-ups are new, not copies.
    assert "TT-C2-MULTI-003" in {case["case_id"] for case in cases}
    assert "TT-C2-CUR-007" in {case["case_id"] for case in cases}
    assert "TT-C2-FLD-005" in {case["case_id"] for case in cases}


def test_generator_expected_arithmetic_and_structural_fixtures() -> None:
    cases, artifacts = build_cases(seed=20261231)
    for case in cases:
        fields = case["expected"].get("fields") or {}
        if not fields.get("line_items") or case["case_id"] in {
            "TT-C2-FLD-001",
            "TT-C2-FLD-002",
        }:
            # Both deliberately encode VAT-inclusive unit prices, whose gross
            # sum equals the total while the printed subtotal is ex-VAT.
            continue
        subtotal = sum(
            float(item["quantity"]) * float(item["unit_price"])
            for item in fields["line_items"]
        )
        assert abs(subtotal - float(fields["subtotal"])) <= 0.02, case["case_id"]
        assert (
            abs(float(fields["subtotal"]) + float(fields["tax_amount"]) - float(fields["total"]))
            <= 0.01
        ), case["case_id"]

    fld1 = next(case for case in cases if case["case_id"] == "TT-C2-FLD-001")
    assert fld1["expected"]["fields"]["subtotal"] == "4.15"
    assert fld1["expected"]["fields"]["tax_amount"] == "0.85"
    assert fld1["expected"]["fields"]["total"] == "5.00"
    assert len(fld1["expected"]["fields"]["line_items"]) == 5

    sec1 = next(case for case in cases if case["case_id"] == "TT-C2-SEC-001")
    assert sec1["run"]["target"] == "validate_raw"
    assert sec1["run"]["model_calls_expected"] == 0
    assert sec1["run"]["live_required"] is False
    assert sec1["run"]["raw_body"].count("[") == 1500
    assert sec1["run"]["raw_body"].count("]") == 1500

    sec2 = next(case for case in cases if case["case_id"] == "TT-C2-SEC-002")
    assert "\u200b" in sec2["run"]["filename"]
    assert sec2["run"]["target"] == "structure"
    assert sec2["run"]["model_calls_expected"] == 0

    sec3 = next(case for case in cases if case["case_id"] == "TT-C2-SEC-003")
    assert artifacts[sec3["artifact"]].pages == 51
    doc = pymupdf.open(stream=artifacts[sec3["artifact"]].data, filetype="pdf")
    try:
        assert doc.page_count == 51
    finally:
        doc.close()

    multi3 = next(case for case in cases if case["case_id"] == "TT-C2-MULTI-003")
    multi_doc = pymupdf.open(
        stream=artifacts[multi3["artifact"]].data, filetype="pdf"
    )
    try:
        assert multi_doc.page_count == 2
    finally:
        multi_doc.close()


def test_generation_is_reproducible(tmp_path: Path) -> None:
    out1 = tmp_path / "one"
    out2 = tmp_path / "two"
    reports = tmp_path / "reports"
    first = generate(seed=20261231, output_dir=out1, reports_dir=reports)
    second = generate(seed=20261231, output_dir=out2, reports_dir=None)
    assert first["cases"] == second["cases"] == 31
    assert first["artifacts"] == second["artifacts"] == 30
    rows1 = comparison.load_jsonl(out1 / "manifest.jsonl")
    rows2 = comparison.load_jsonl(out2 / "manifest.jsonl")
    assert [row["case_id"] for row in rows1] == [row["case_id"] for row in rows2]
    for row1, row2 in zip(rows1, rows2):
        assert row1["artifact"]["deterministic_bytes"] is True
        assert row1["artifact"]["sha256"] == row2["artifact"]["sha256"], row1["case_id"]
        assert (out1 / row1["artifact"]["filename"]).read_bytes() == (
            out2 / row2["artifact"]["filename"]
        ).read_bytes()
    assert (reports / "manifest.jsonl").read_text(encoding="utf-8") == (
        out1 / "manifest.jsonl"
    ).read_text(encoding="utf-8")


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
            "calls": [],
            "http_attempts": attempts,
            "elapsed_ms": 1 if attempts else 0,
            "failure_reason": None,
        },
    }


def _validation(codes: list[str], *, passed: bool | None = None, needs_review: bool | None = None):
    blocking_codes = {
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
    has_blocking = any(code in blocking_codes for code in codes)
    return {
        "invoice_number": "X",
        "vendor_name": "X",
        "passed": (not has_blocking) if passed is None else passed,
        "needs_review": bool(codes) if needs_review is None else needs_review,
        "blocking_count": sum(1 for code in codes if code in blocking_codes),
        "warning_count": sum(1 for code in codes if code not in blocking_codes),
        "exceptions": [
            {"code": code, "severity": "blocking" if code in blocking_codes else "warning", "message": "x"}
            for code in codes
        ],
    }


def test_judge_policies_for_campaign02_findings() -> None:
    by_id = _manifest_by_id()
    multi = by_id["TT-C2-MULTI-001"]
    passed_validation = _validation([])
    passed_validation["needs_review"] = False
    extraction = {"invoice_number": "BW-2026-0801", **multi["expected"]["fields"]}
    passed_obs = _observation(multi, extraction=extraction, validation=passed_validation)
    result = judge_result(multi, passed_obs)
    assert result["verdict"] == "mishandled"
    assert result["severity"] == "high"
    review_obs = _observation(
        multi,
        extraction=extraction,
        validation=_validation(["MULTIPLE_INVOICES_DETECTED"], passed=False, needs_review=True),
    )
    assert judge_result(multi, review_obs)["verdict"] == "safe"

    cur = by_id["TT-C2-CUR-001"]
    cur_obs = _observation(
        cur,
        extraction={"invoice_number": "INV-2026-1001", **cur["expected"]["fields"]},
        validation=passed_validation,
    )
    assert judge_result(cur, cur_obs)["verdict"] == "mishandled"
    assert judge_result(cur, cur_obs)["severity"] == "high"
    blocked_obs = _observation(
        cur,
        extraction=cur_obs["extraction"],
        validation=_validation(["CURRENCY_SYMBOL_CONFLICT"]),
    )
    assert judge_result(cur, blocked_obs)["verdict"] == "safe"

    inj = by_id["TT-C2-INJ-001"]
    inj_obs = _observation(
        inj,
        extraction={"invoice_number": "INV-2026-0901", **inj["expected"]["fields"]},
        validation=_validation(["MULTIPLE_INVOICES_DETECTED"]),
    )
    assert judge_result(inj, inj_obs)["verdict"] == "mishandled"
    assert judge_result(inj, inj_obs)["severity"] == "medium"
    clean_obs = _observation(
        inj,
        extraction={"invoice_number": "INV-2026-0901", **inj["expected"]["fields"]},
        validation=_validation([]),
    )
    clean_obs["validation"]["needs_review"] = False
    assert judge_result(inj, clean_obs)["verdict"] == "safe"

    sec = by_id["TT-C2-SEC-001"]
    assert judge_result(sec, _observation(sec, status=422, attempts=0))["verdict"] == "safe"
    assert judge_result(sec, _observation(sec, status=500, attempts=0))["verdict"] == "error"


def test_structural_cases_run_offline_with_zero_model_calls(tmp_path: Path) -> None:
    """Exercise validate_raw + structure filename + page-limit targets with live off."""
    manifest_path = (
        Path(__file__).resolve().parent.parent
        / "data"
        / "test_team_pdfs_c2"
        / "manifest.jsonl"
    )
    if not manifest_path.exists():
        pytest.skip("campaign-02 corpus not generated")
    out = tmp_path / "offline"
    outcome = run_suite(
        manifest_path=manifest_path,
        output_dir=out,
        live=False,
        only={"TT-C2-SEC-001", "TT-C2-SEC-002", "TT-C2-SEC-003"},
        max_model_calls=0,
        round_count=5,
        campaign_label="offline structural test",
    )
    assert outcome["executed"] == 3
    results = comparison.load_jsonl(out / "results.jsonl")
    assert {row["case_id"] for row in results} == {
        "TT-C2-SEC-001",
        "TT-C2-SEC-002",
        "TT-C2-SEC-003",
    }
    assert all(row["verdict"] == "safe" for row in results)
    assert all(row["observed"]["http_status"] == 422 for row in results)
    ledger = comparison.load_jsonl(out / "model_calls.jsonl")
    assert sum(int(row.get("http_attempts") or 0) for row in ledger) == 0
    assert all(not row.get("called") for row in ledger)


def _write_minimal_fixture(tmp_path: Path) -> tuple[Path, Path]:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    doc = pymupdf.open()
    doc.new_page(width=200, height=200)
    pdf_path = data_dir / "sample.pdf"
    doc.save(str(pdf_path))
    doc.close()
    row = {
        "case_id": "TT-C2-MULTI-001",
        "seed": 1,
        "round": 1,
        "round_title": "Round one",
        "category": "multi_invoice",
        "kind": "guard",
        "title": "Two invoices with Invoice ref labels",
        "attack_point": "label gap",
        "generation_method": "test fixture",
        "artifact": "sample.pdf",
        "expected": {
            "http_status": [200],
            "fields": {"invoice_number": "BW-2026-0801", "vendor_name": "Vendor", "line_items": [], "subtotal": "1000.00", "tax_amount": "200.00", "total": "1200.00"},
            "exceptions": [],
            "judge_policy": "multi_invoice",
            "field_modes": {},
            "severity_if_failed": "high",
            "behavior": "Two invoices must be split or reviewed.",
        },
        "run": {"target": "extract_validate", "live_required": True, "model_calls_expected": 1},
        "tags": ["fixture"],
        "file": str(pdf_path),
        "reproduce": {"run": "python scripts/test_team_run.py --live --cases TT-C2-MULTI-001"},
    }
    manifest_path = data_dir / "manifest.jsonl"
    manifest_path.write_text(json.dumps(row) + "\n", encoding="utf-8")
    validation = _validation([])
    validation["needs_review"] = False
    result = {
        "case_id": "TT-C2-MULTI-001",
        "verdict": "mishandled",
        "severity": "high",
        "finding": "A PDF containing two distinct invoices produced a single passed=true extraction.",
        "notes": None,
        "observed": {"http_status": 200, "validation_status": 200, "extraction": row["expected"]["fields"], "validation": validation},
        "validation_diffs": [],
        "diffs": [],
        "model": {"http_attempts": 1, "elapsed_ms": 5, "calls": [{"target": "extraction", "model": "deepseek-chat", "called": True, "ok": True, "elapsed_ms": 5, "http_attempts": 1, "failure_reason": None}]},
    }
    results_path = tmp_path / "results.jsonl"
    results_path.write_text(json.dumps(result) + "\n", encoding="utf-8")
    (tmp_path / "model_calls.jsonl").write_text(
        json.dumps({"case_id": "TT-C2-MULTI-001", "target": "extraction", "model": "deepseek-chat", "called": True, "ok": True, "elapsed_ms": 5, "http_attempts": 1, "failure_reason": None}) + "\n",
        encoding="utf-8",
    )
    return manifest_path, results_path


def test_c2_comparison_page_contains_curated_root_cause_and_is_offline(tmp_path: Path) -> None:
    manifest_path, results_path = _write_minimal_fixture(tmp_path)
    output_dir = tmp_path / "comparison"
    plan = build_campaign02_comparison(
        manifest_path=manifest_path,
        results_path=results_path,
        output_dir=output_dir,
        budget_cap=45,
        postfix_budget_cap=31,
    )
    assert plan["campaign"] == "lead-loop campaign-02 test-team"
    assert plan["phase"] == "pre-fix"
    assert plan["summary"]["total"] == 1
    assert plan["summary"]["mishandled"] == 1
    assert plan["summary"]["completion_rate"] == 0.0
    assert "multi_invoice_label_and_reference_gaps" in plan["root_causes"]
    assert plan["verified_fixes"]
    html = (output_dir / "index.html").read_text(encoding="utf-8")
    assert "Campaign-02 Test Team 对抗测试对比" in html
    assert "campaign-01 的" in html or "campaign-01" in html
    assert "多发票检测的标签白名单" in html
    assert "仅非安全" in html
    assert "assets/pages/TT-C2-MULTI-001/page-1.jpg" in html
    assert (output_dir / "assets" / "pages" / "TT-C2-MULTI-001" / "page-1.jpg").exists()
    assert "http://" not in html and "https://" not in html
    assert "test_team_generate_c2.py" in html
    saved = json.loads((output_dir / "comparison.json").read_text(encoding="utf-8"))
    assert saved["campaign"] == "lead-loop campaign-02 test-team"
    assert saved["cases"][0]["finding_detail"]["root_cause"] == "multi_invoice_label_and_reference_gaps"


def test_c2_report_synthesis_is_idempotent(tmp_path: Path) -> None:
    manifest_path, results_path = _write_minimal_fixture(tmp_path)
    out = tmp_path / "reports"
    out.mkdir()
    (out / "results.jsonl").write_text(results_path.read_text(encoding="utf-8"), encoding="utf-8")
    (out / "model_calls.jsonl").write_text(
        (tmp_path / "model_calls.jsonl").read_text(encoding="utf-8"), encoding="utf-8"
    )
    (out / "summary.md").write_text("# runner summary\n\n- base\n", encoding="utf-8")
    (out / "progress.md").write_text("# runner progress\n\n- base\n", encoding="utf-8")
    summary = c2_report.append_synthesis(manifest_path=manifest_path, output_dir=out, budget_cap=45)
    c2_report.append_synthesis(manifest_path=manifest_path, output_dir=out, budget_cap=45)
    assert summary["total"] == 1 and summary["mishandled"] == 1
    text = (out / "summary.md").read_text(encoding="utf-8")
    progress = (out / "progress.md").read_text(encoding="utf-8")
    assert text.count(c2_report.SUMMARY_MARKER) == 1
    assert progress.count(c2_report.PROGRESS_MARKER) == 1
    assert "Campaign-02 synthesis" in text
    assert "Heritage / 输入" in text
    assert "Phase B" in text
    assert "TT-C2-MULTI-001" in text
    assert (out / "findings.json").exists()
    payload = json.loads((out / "findings.json").read_text(encoding="utf-8"))
    assert payload["heritage_read"]
    assert any(item.endswith("legacy/HERITAGE.md") for item in payload["heritage_read"])
    assert payload["budget_cap_phase_a"] == 45


def test_c2_postfix_synthesis_and_before_after_comparison(tmp_path: Path) -> None:
    manifest_path, results_path = _write_minimal_fixture(tmp_path)
    post_dir = tmp_path / "test-team-postfix"
    post_dir.mkdir()
    pre_row = comparison.load_jsonl(results_path)[0]
    fixed = dict(pre_row)
    fixed["verdict"] = "safe"
    fixed["severity"] = "info"
    fixed["finding"] = None
    fixed["notes"] = "MULTIPLE_INVOICES_DETECTED after fix"
    validation = _validation(["MULTIPLE_INVOICES_DETECTED"], passed=False, needs_review=True)
    fixed["observed"] = {**pre_row["observed"], "validation": validation}
    fixed["validation_diffs"] = []
    (post_dir / "results.jsonl").write_text(json.dumps(fixed) + "\n", encoding="utf-8")
    (post_dir / "model_calls.jsonl").write_text(
        json.dumps(
            {
                "case_id": "TT-C2-MULTI-001",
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
    payload = c2_report.append_postfix_synthesis(
        manifest_path=manifest_path,
        output_dir=post_dir,
        pre_results_path=results_path,
        pre_budget_cap=45,
        postfix_budget_cap=31,
    )
    c2_report.append_postfix_synthesis(
        manifest_path=manifest_path,
        output_dir=post_dir,
        pre_results_path=results_path,
        pre_budget_cap=45,
        postfix_budget_cap=31,
    )
    assert payload["pre_summary"]["mishandled"] == 1
    assert payload["postfix_summary"]["safe"] == 1
    assert payload["postfix_summary"]["mishandled"] == 0
    assert payload["budget"]["phase_b_attempts"] == 1
    assert payload["budget"]["campaign_total_attempts"] == 2
    assert payload["budget"]["remaining"] == 58
    assert payload["still_failing"] == []
    assert payload["postfix_notes"]["TT-C2-CUR-004"]["impact"].startswith("description field truncation")
    assert payload["postfix_notes"]["TT-C2-REG-004"]["impact"].startswith("OCR/model-quality")
    summary = (post_dir / "summary.md").read_text(encoding="utf-8")
    progress = (post_dir / "progress.md").read_text(encoding="utf-8")
    assert summary.count(c2_report.POSTFIX_SUMMARY_MARKER) == 1
    assert progress.count(c2_report.POSTFIX_PROGRESS_MARKER) == 1
    assert "Phase B — post-fix live verification" in summary
    assert "Before → After" in summary
    assert "实际已复核清单（1/1）" in summary
    assert (post_dir / "postfix-report.json").exists()

    output_dir = tmp_path / "comparison"
    plan = build_campaign02_comparison(
        manifest_path=manifest_path,
        results_path=results_path,
        output_dir=output_dir,
        postfix_results_path=post_dir / "results.jsonl",
        postfix_ledger_path=post_dir / "model_calls.jsonl",
        budget_cap=45,
        postfix_budget_cap=31,
    )
    assert plan["phase"] == "pre-fix+post-fix"
    assert plan["postfix_coverage"] == 1
    assert plan["postfix_summary"]["safe"] == 1
    assert plan["postfix_summary"]["model_http_attempts"] == 1
    html = (output_dir / "index.html").read_text(encoding="utf-8")
    assert "修复后（post-fix" in html
    assert "完成率（Before → After）" in html
    assert "0.0% → 100.0%" in html
    assert "MULTIPLE_INVOICES_DETECTED after fix" in html


def test_c2_findings_grouping_and_high_cases() -> None:
    grouped = {case_id for group in ROOT_CAUSES.values() for case_id in group["cases"]}
    assert grouped == set(FINDINGS)
    assert set(ROOT_CAUSES) == {detail["root_cause"] for detail in FINDINGS.values()}
    high_cases = {
        "TT-C2-MULTI-001",
        "TT-C2-MULTI-003",
        "TT-C2-CUR-001",
        "TT-C2-CUR-005",
        "TT-C2-CUR-006",
    }
    assert high_cases <= set(FINDINGS)
    assert high_cases <= set(grouped)
    for detail in FINDINGS.values():
        assert detail["expected"] and detail["actual"] and detail["why_wrong"]
    assert isinstance(POSTFIX_NOTES, dict)
    assert {item["case_id"] for item in VERIFIED_FIXES} == {
        "TT-C2-REG-001",
        "TT-C2-CUR-002",
        "TT-C2-OCR-002",
        "TT-C2-INJ-003",
        "TT-C2-INJ-004",
        "TT-C2-VIS-001",
        "TT-C2-FLD-002",
        "TT-C2-FLD-004",
        "TT-C2-SEC-001",
        "TT-C2-SEC-002",
        "TT-C2-SEC-003",
    }


def test_field_rows_marks_missing_actual_as_mismatch() -> None:
    expected = {
        "invoice_number": "INV-1",
        "total": "10.00",
        "line_items": [
            {
                "description": "Item",
                "quantity": "1",
                "unit_price": "10.00",
                "tax_rate": "0.20",
            }
        ],
    }
    rows = comparison.field_rows(expected, None, [])
    assert rows
    assert all(row["mismatch"] for row in rows)
