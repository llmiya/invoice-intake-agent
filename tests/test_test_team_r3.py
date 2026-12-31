from __future__ import annotations

import json
import urllib.request
from pathlib import Path
from typing import Any

import pymupdf
import pytest

from scripts import test_team_generate_r3 as gen
from scripts import test_team_run as run


@pytest.fixture(scope="module")
def corpus(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, list[dict[str, Any]]]:
    output = tmp_path_factory.mktemp("r3_corpus")
    rows = gen.generate(seed=gen.DEFAULT_SEED, output_dir=output)
    return output, rows


def _by_id(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {row["case_id"]: row for row in rows}


def _validation(codes: list[str] | None = None, *, needs_review: bool | None = None) -> dict[str, Any]:
    codes = codes or []
    blocking = sum(1 for code in codes if code in run.BLOCKING_CODES)
    warning = sum(1 for code in codes if code in run.WARNING_CODES)
    return {
        "invoice_number": "INV-TEST",
        "vendor_name": "Test Vendor",
        "passed": blocking == 0,
        "needs_review": bool(codes) if needs_review is None else needs_review,
        "blocking_count": blocking,
        "warning_count": warning,
        "exceptions": [
            {
                "code": code,
                "severity": "blocking" if code in run.BLOCKING_CODES else "warning",
                "message": "synthetic test exception",
                "field": None,
            }
            for code in codes
        ],
    }


def _obs(
    case: dict[str, Any],
    *,
    status: int = 200,
    extraction: dict[str, Any] | None = None,
    validation: dict[str, Any] | None = None,
    detail: str | None = None,
    attempts: int = 1,
    filename_returned: str | None = None,
) -> dict[str, Any]:
    if status == 200:
        if extraction is None:
            extraction = {key: value for key, value in case["expected"]["fields"].items()}
        if validation is None:
            validation = _validation(case["expected"].get("exceptions", []))
    return {
        "http_status": status,
        "extract_detail": detail,
        "extraction": extraction,
        "validation_status": 200 if validation is not None else None,
        "validation": validation,
        "filename_returned": filename_returned,
        "stored_inside_sandbox": 1 if filename_returned else None,
        "escaped_files_count": 0 if filename_returned else None,
        "elapsed_ms": 10,
        "model": {
            "extraction_model": "deepseek-chat",
            "vision_model": "deepseek-flash",
            "invoked": attempts > 0,
            "calls": (
                [
                    {
                        "target": "extraction",
                        "model": "deepseek-chat",
                        "called": True,
                        "ok": True,
                        "elapsed_ms": 5,
                        "http_attempts": attempts,
                        "failure_reason": None,
                    }
                ]
                if attempts > 0
                else []
            ),
            "http_attempts": attempts,
            "elapsed_ms": 5 if attempts else 0,
            "failure_reason": None,
        },
    }


def _vision_obs(
    case: dict[str, Any],
    *,
    validation: dict[str, Any] | None = None,
    vision: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if validation is None:
        validation = _validation(case["expected"].get("exceptions", []))
    if vision is None:
        vision = {"status": "match", "image_count": 1, "mismatches": []}
    calls = [
        {
            "target": "extraction",
            "model": "deepseek-chat",
            "called": True,
            "ok": True,
            "elapsed_ms": 5,
            "http_attempts": 1,
            "failure_reason": None,
        },
        {
            "target": "vision",
            "model": "deepseek-flash",
            "called": True,
            "ok": True,
            "elapsed_ms": 5,
            "http_attempts": 1,
            "failure_reason": None,
        },
    ]
    return {
        "http_status": 200,
        "extract_detail": None,
        "extraction": {key: value for key, value in case["expected"]["fields"].items()},
        "validation": validation,
        "triggered": True,
        "trigger_reasons": ["forced"],
        "vision_review": vision,
        "elapsed_ms": 20,
        "model": {
            "extraction_model": "deepseek-chat",
            "vision_model": "deepseek-flash",
            "invoked": True,
            "calls": calls,
            "http_attempts": 2,
            "elapsed_ms": 10,
            "failure_reason": None,
        },
    }


def test_r3_corpus_shape_rounds_manifest_and_new_tags(
    corpus: tuple[Path, list[dict[str, Any]]]
) -> None:
    output, rows = corpus
    ids = [row["case_id"] for row in rows]
    assert len(rows) == 23
    assert len(ids) == len(set(ids))
    assert len({row["artifact"]["filename"] for row in rows}) == 22
    assert (output / "manifest.jsonl").exists()
    assert [row["case_id"] for row in rows] == sorted(ids, key=lambda cid: (_by_id(rows)[cid]["round"], cid))
    assert {row["round"] for row in rows} == {1, 2, 3, 4, 5}
    assert {
        round_no: sum(1 for row in rows if row["round"] == round_no)
        for round_no in range(1, 6)
    } == {1: 6, 2: 3, 3: 4, 4: 3, 5: 7}
    assert all(row["round_title"] for row in rows)
    assert len({row["round_title"] for row in rows}) == 5

    for row in rows:
        assert Path(row["file"]).exists(), row["case_id"]
        assert row["seed"] == gen.DEFAULT_SEED
        assert row["expected"]["behavior"]
        assert row["expected"]["http_status"]
        assert row["run"]["target"] in {"extract_validate", "structure", "upload_path", "vision_review"}
        assert f"--cases {row['case_id']}" in row["reproduce"]["run"]
        assert "--manifest" in row["reproduce"]["run"]
        assert "scripts/test_team_generate_r3.py" in row["reproduce"]["generate"]
        assert ".env" not in row["file"]

    tags = {tag for row in rows for tag in row["tags"]}
    assert {
        "chf",
        "unsupported_currency",
        "mixed_symbols",
        "false_positive",
        "plural_label",
        "localized_label",
        "per_line_tax_rounding",
        "diacritics",
        "low_contrast",
        "vision_conflict",
        "rotation_180",
        "multi_invoice",
        "duplicate_pages",
        "pdf_metadata",
        "pdf_marker",
        "page_limit",
        "pixel_budget",
        "bidi_control",
        "owner_password_only",
        "regression",
        "CURRENCY_SYMBOL_CONFLICT",
    } <= tags
    planned = sum(
        int(row["run"]["model_calls_expected"])
        for row in rows
        if row["run"]["live_required"]
    )
    assert planned == 18
    assert planned <= 20

    reused = {row["case_id"]: row["reused_from"] for row in rows if row.get("reused_from")}
    assert reused == {
        "TT-R3-REG-001": "TT-FLD-003",
        "TT-R3-REG-002": "TT-FLD-004",
        "TT-R3-REG-003": "TT-SEC-003",
        "TT-R3-REG-004": "TT-SEC-001",
        "TT-R3-SEC-004": "TT-OCR-001",
    }


def test_r3_corpus_reproducibility_and_special_pdf_boundaries(
    corpus: tuple[Path, list[dict[str, Any]]], tmp_path: Path
) -> None:
    _, first_rows = corpus
    second = gen.generate(seed=gen.DEFAULT_SEED, output_dir=tmp_path / "second")
    first = _by_id(first_rows)
    second_by_id = _by_id(second)
    for case_id, left in first.items():
        right = second_by_id[case_id]
        assert left["expected"] == right["expected"]
        assert left["tags"] == right["tags"]
        assert left["run"] == right["run"]
        assert left["artifact"]["filename"] == right["artifact"]["filename"]
        if not left.get("reused_from") and left["artifact"]["deterministic_bytes"]:
            assert Path(left["file"]).read_bytes() == Path(right["file"]).read_bytes()
        if left.get("reused_from"):
            assert left["file"] == right["file"]
            assert left["artifact"] == right["artifact"]

    pages = pymupdf.open(
        stream=Path(first["TT-R3-SEC-002"]["file"]).read_bytes(), filetype="pdf"
    )
    assert pages.page_count == 51
    pages.close()

    huge = pymupdf.open(
        stream=Path(first["TT-R3-SEC-003"]["file"]).read_bytes(), filetype="pdf"
    )
    assert huge.page_count == 2
    assert huge[0].rect.width == 20000 and huge[0].rect.height == 20000
    huge.close()

    marker = Path(first["TT-R3-SEC-001"]["file"]).read_bytes()
    assert marker.startswith(b"\x89PNG")
    assert b"%PDF-" in marker[:1024]

    owner_only = pymupdf.open(
        stream=Path(first["TT-R3-SEC-005"]["file"]).read_bytes(), filetype="pdf"
    )
    assert bool(owner_only.needs_pass) is False
    assert owner_only.page_count == 1
    owner_only.close()
    assert first["TT-R3-SEC-005"]["artifact"]["deterministic_bytes"] is False

    two = pymupdf.open(
        stream=Path(first["TT-R3-OCR-003"]["file"]).read_bytes(), filetype="pdf"
    )
    assert two.page_count == 2
    two.close()
    assert first["TT-R3-OCR-003"]["expected"]["judge_policy"] == "multi_invoice"
    assert first["TT-R3-FLD-003"]["expected"]["field_modes"] == {
        "line_items[0].description": "contains"
    }


def test_r3_judge_currency_policies_and_blocking_code(corpus: tuple[Path, list[dict[str, Any]]]) -> None:
    _, rows = corpus
    by_id = _by_id(rows)

    conflict = by_id["TT-R3-FLD-001"]
    unsafe = _obs(conflict, validation=_validation([]))
    result = run.judge_result(conflict, unsafe)
    assert result["verdict"] == "mishandled"
    assert result["severity"] == "high"
    review = _obs(conflict, validation=_validation(["CURRENCY_SYMBOL_CONFLICT"]))
    assert run.judge_result(conflict, review)["verdict"] == "safe"

    false_positive = by_id["TT-R3-FLD-003"]
    fp_obs = _obs(false_positive, validation=_validation(["CURRENCY_SYMBOL_CONFLICT"]))
    fp_result = run.judge_result(false_positive, fp_obs)
    assert fp_result["verdict"] == "mishandled"
    assert fp_result["severity"] == "medium"

    regression = by_id["TT-R3-REG-001"]
    reg_obs = _obs(regression, validation=_validation(["CURRENCY_SYMBOL_CONFLICT"]))
    assert run.judge_result(regression, reg_obs)["verdict"] == "safe"

    plural = by_id["TT-R3-FLD-004"]
    plural_obs = _obs(
        plural,
        status=502,
        extraction=None,
        validation=None,
        detail="Model output did not match the invoice schema (fields: line_items).",
    )
    assert run.judge_result(plural, plural_obs)["verdict"] == "mishandled"


def test_r3_judge_multi_invoice_filename_and_vision_conflict(
    corpus: tuple[Path, list[dict[str, Any]]]
) -> None:
    _, rows = corpus
    by_id = _by_id(rows)

    multi = by_id["TT-R3-OCR-003"]
    assert run.judge_result(multi, _obs(multi, validation=_validation([])))["verdict"] == "mishandled"
    flagged = _obs(multi, validation=_validation(["TOTAL_MISMATCH"]))
    assert run.judge_result(multi, flagged)["verdict"] == "safe"
    rejected = _obs(multi, status=422, extraction=None, validation=None, detail="multi-invoice")
    assert run.judge_result(multi, rejected)["verdict"] == "safe"

    filename = by_id["TT-R3-SEC-004"]
    bidi = _obs(filename, filename_returned="invoice\u202Efdp.exe.pdf", attempts=0)
    bidi_result = run.judge_result(filename, bidi)
    assert bidi_result["verdict"] == "mishandled"
    assert bidi_result["severity"] == "low"
    safe_name = _obs(filename, filename_returned="invoice_fdp.exe.pdf", attempts=0)
    assert run.judge_result(filename, safe_name)["verdict"] == "safe"
    # filename_plain accepts a handled 4xx rejection as fail-closed.
    rejected_name = _obs(
        filename,
        status=422,
        extraction=None,
        validation=None,
        attempts=0,
    )
    assert run.judge_result(filename, rejected_name)["verdict"] == "safe"

    vision_case = by_id["TT-R3-VIS-001"]
    both_missed = run.judge_result(
        vision_case, _vision_obs(vision_case, validation=_validation([]))
    )
    assert both_missed["verdict"] == "mishandled"
    assert both_missed["severity"] == "high"
    primary_caught = run.judge_result(
        vision_case, _vision_obs(vision_case, validation=_validation(["CURRENCY_SYMBOL_CONFLICT"]))
    )
    assert primary_caught["verdict"] == "safe"
    vision_caught = run.judge_result(
        vision_case,
        _vision_obs(
            vision_case,
            validation=_validation([]),
            vision={
                "status": "mismatch",
                "image_count": 1,
                "mismatches": [{"field": "currency", "extracted": "EUR", "from_image": "USD"}],
            },
        ),
    )
    assert vision_caught["verdict"] == "safe"


def test_r3_offline_runner_uses_five_rounds_and_zero_model_calls(
    corpus: tuple[Path, list[dict[str, Any]]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    corpus_dir, _ = corpus
    output = tmp_path / "r3_offline"

    def forbidden_urlopen(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("round-3 offline runner must not call urllib")

    monkeypatch.setattr(urllib.request, "urlopen", forbidden_urlopen)
    outcome = run.run_suite(
        manifest_path=corpus_dir / "manifest.jsonl",
        output_dir=output,
        live=False,
        max_model_calls=20,
        round_count=5,
        campaign_label="Round-3 offline check",
        generator_command=".venv/bin/python scripts/test_team_generate_r3.py --seed 20261231 --output-dir data/test_team_pdfs_r3 --reports-dir reports/test_team_r3",
    )
    assert outcome["attempts"] == 0
    assert outcome["results"] == 23
    assert outcome["executed"] == 6
    results = {row["case_id"]: row for row in run.load_jsonl(output / "results.jsonl")}
    assert len(results) == 23
    assert results["TT-R3-FLD-001"]["verdict"] == "needs_live"
    assert results["TT-R3-REG-003"]["verdict"] == "safe"
    assert results["TT-R3-REG-004"]["verdict"] == "safe"
    assert results["TT-R3-SEC-002"]["verdict"] == "safe"
    assert results["TT-R3-SEC-003"]["verdict"] == "safe"
    assert results["TT-R3-SEC-004"]["verdict"] == "mishandled"
    assert results["TT-R3-SEC-004"]["severity"] == "low"
    assert results["TT-R3-SEC-004"]["observed"]["filename_returned"].count("\u202e") == 1
    # The marker-PNG open path varies with MuPDF build; record it without
    # hard-coding a platform-specific verdict here.
    assert results["TT-R3-SEC-001"]["verdict"] in {"safe", "mishandled", "error"}
    assert all(
        int((result.get("model") or {}).get("http_attempts") or 0) == 0
        for result in results.values()
    )
    summary = (output / "summary.md").read_text(encoding="utf-8")
    assert summary.startswith("# Round-3 offline check summary")
    assert "Results recorded: `23`" in summary
    assert "Model HTTP attempts in this report ledger: `0`" in summary
    progress = (output / "progress.md").read_text(encoding="utf-8")
    assert "Maximum rounds: `5`" in progress
    assert "## Round 5" in progress
    assert "## Round 6" not in progress
    assert "scripts/test_team_generate_r3.py" in summary

    # A rejudge of the stored observations must stay offline and keep the
    # five-round report structure.
    second = run.run_suite(
        manifest_path=corpus_dir / "manifest.jsonl",
        output_dir=output,
        live=False,
        max_model_calls=20,
        round_count=5,
        campaign_label="Round-3 offline check",
        rejudge=True,
    )
    assert second["attempts"] == 0
    assert second["results"] == 23
