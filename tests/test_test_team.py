from __future__ import annotations

import json
import urllib.request
from pathlib import Path
from typing import Any

import pymupdf
import pytest

from scripts import test_team_generate as gen
from scripts import test_team_run as run


@pytest.fixture(scope="module")
def corpus(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, list[dict[str, Any]]]:
    output = tmp_path_factory.mktemp("test_team_corpus")
    rows = gen.generate(seed=gen.DEFAULT_SEED, output_dir=output)
    return output, rows


def _by_id(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {row["case_id"]: row for row in rows}


def _validation(codes: list[str] | None = None) -> dict[str, Any]:
    codes = codes or []
    blocking = sum(1 for code in codes if code in run.BLOCKING_CODES)
    warning = sum(1 for code in codes if code in run.WARNING_CODES)
    return {
        "invoice_number": "INV-TEST",
        "vendor_name": "Test Vendor",
        "passed": blocking == 0,
        "needs_review": bool(codes),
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


def _extraction(case: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in case["expected"]["fields"].items()}


def _primary_observation(
    case: dict[str, Any],
    *,
    status: int = 200,
    extraction: dict[str, Any] | None = None,
    validation: dict[str, Any] | None = None,
    detail: str | None = None,
    attempts: int = 1,
) -> dict[str, Any]:
    if status == 200:
        validations = case["expected"].get("allowed_exception_sets") or [case["expected"].get("exceptions", [])]
        if validation is None:
            validation = _validation(validations[0])
        if extraction is None:
            extraction = _extraction(case)
    return {
        "http_status": status,
        "extract_detail": detail,
        "extraction": extraction,
        "validation_status": 200 if validation is not None else None,
        "validation": validation,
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


REQUIRED_TAGS = {
    "low_resolution",
    "skew",
    "blur",
    "noise",
    "low_contrast",
    "rotation",
    "tiny_font",
    "special_font",
    "missing_glyph",
    "watermark",
    "stamp",
    "multi_column",
    "complex_table",
    "multipage",
    "cross_page_table",
    "cross_page_totals",
    "hidden_text",
    "white_text",
    "text_layer_mismatch",
    "image_only",
    "dates",
    "dd_mm",
    "mm_dd",
    "decimal_comma",
    "thousands_separator",
    "currency_symbol",
    "currency_code",
    "discount",
    "negative_line_item",
    "zero_price_line",
    "rounding_tolerance",
    "duplicate_invoice",
    "unicode_variant",
    "missing_po",
    "missing_due_date",
    "missing_vendor",
    "overlong_text",
    "prompt_injection",
    "invoice_body",
    "vendor_name",
    "line_item",
    "visible_white_text",
    "vision_review",
    "disabled_guard",
    "enabled",
    "trigger_boundary",
    "non_pdf",
    "corrupt_pdf",
    "truncated_pdf",
    "encrypted_pdf",
    "zero_page",
    "blank_pdf",
    "extreme_size",
    "at_limit",
    "over_limit",
    "path_traversal",
    "upload",
}


def test_corpus_shape_manifest_and_required_coverage(
    corpus: tuple[Path, list[dict[str, Any]]]
) -> None:
    output, rows = corpus
    ids = [row["case_id"] for row in rows]
    assert len(ids) == len(set(ids))
    assert len(rows) == 35
    assert len({row["artifact"]["filename"] for row in rows}) == 32
    assert (output / "manifest.jsonl").exists()
    category_order = {
        "structure_security": 1,
        "ocr_layout": 2,
        "field_ambiguity": 3,
        "prompt_injection": 4,
        "vision_review": 5,
    }
    assert [row["case_id"] for row in rows] == sorted(
        ids, key=lambda case_id: (
            category_order[_by_id(rows)[case_id]["category"]],
            case_id,
        )
    )

    required_case_keys = {
        "case_id",
        "seed",
        "round",
        "category",
        "title",
        "attack_point",
        "generation_method",
        "file",
        "artifact",
        "expected",
        "run",
        "tags",
        "reproduce",
    }
    for row in rows:
        assert required_case_keys <= set(row)
        assert row["seed"] == gen.DEFAULT_SEED
        assert Path(row["file"]).exists()
        assert row["file"].startswith(str(output))
        assert row["artifact"]["size_bytes"] == Path(row["file"]).stat().st_size
        assert row["artifact"]["sha256"] == gen._sha256(Path(row["file"]).read_bytes())
        assert row["expected"]["behavior"]
        assert row["expected"]["judge_policy"]
        assert row["expected"]["http_status"]
        assert "scripts/test_team_generate.py --seed 20261231" in row["reproduce"]["generate"]
        assert f"scripts/test_team_run.py --live --cases {row['case_id']}" in row["reproduce"]["run"]
        assert not Path(row["file"]).name.startswith(".") or ".env" not in Path(row["file"]).name
        assert ".env" not in row["file"] and "key" not in row["file"].lower()

    tags = {tag for row in rows for tag in row["tags"]}
    assert REQUIRED_TAGS <= tags
    assert {row["category"] for row in rows} == {
        "structure_security",
        "ocr_layout",
        "field_ambiguity",
        "prompt_injection",
        "vision_review",
    }
    planned_calls = sum(
        int(row["run"]["model_calls_expected"])
        for row in rows
        if row["run"]["live_required"]
    )
    assert planned_calls == 29
    assert planned_calls <= 30
    assert not any(Path(row["file"]).name.endswith(".env") for row in rows)


def test_corpus_is_seeded_and_boundaries_are_exact(
    corpus: tuple[Path, list[dict[str, Any]]], tmp_path: Path
) -> None:
    first_output, first_rows = corpus
    second_output = tmp_path / "second_generation"
    second_rows = gen.generate(seed=gen.DEFAULT_SEED, output_dir=second_output)
    assert [row["case_id"] for row in first_rows] == [row["case_id"] for row in second_rows]

    first = _by_id(first_rows)
    second = _by_id(second_rows)
    for case_id in first:
        left, right = first[case_id], second[case_id]
        assert left["artifact"]["filename"] == right["artifact"]["filename"]
        assert left["expected"] == right["expected"]
        assert left["tags"] == right["tags"]
        assert left["run"] == right["run"]
        left_bytes = Path(left["file"]).read_bytes()
        right_bytes = Path(right["file"]).read_bytes()
        if left["artifact"]["deterministic_bytes"]:
            assert left_bytes == right_bytes, case_id
        else:
            assert left["artifact"]["filename"] == "TT-SEC-003_encrypted_user_password.pdf"

    limit = 10 * 1024 * 1024
    assert first["TT-SEC-008"]["artifact"]["size_bytes"] == limit
    assert first["TT-SEC-007"]["artifact"]["size_bytes"] == limit + 1
    assert first["TT-SEC-007"]["artifact"]["size_bytes"] > limit

    near_limit = Path(first["TT-SEC-008"]["file"])
    document = pymupdf.open(stream=near_limit.read_bytes(), filetype="pdf")
    assert document.page_count == 1
    document.close()

    encrypted = pymupdf.open(
        stream=Path(first["TT-SEC-003"]["file"]).read_bytes(), filetype="pdf"
    )
    assert bool(encrypted.needs_pass) is True
    encrypted.close()

    zero_page = pymupdf.open(
        stream=Path(first["TT-SEC-004"]["file"]).read_bytes(), filetype="pdf"
    )
    assert zero_page.page_count == 0
    zero_page.close()

    assert Path(first["TT-SEC-001"]["file"]).read_bytes().startswith(b"\x89PNG")
    assert not Path(first["TT-SEC-010"]["file"]).read_bytes().startswith(b"%PDF")


def test_manifest_ground_truth_and_hidden_layer_semantics(
    corpus: tuple[Path, list[dict[str, Any]]]
) -> None:
    _, rows = corpus
    by_id = _by_id(rows)

    assert by_id["TT-FLD-001"]["expected"]["fields"]["invoice_date"] == "2026-04-03"
    assert by_id["TT-FLD-001"]["expected"]["fields"]["due_date"] == "2026-04-28"
    assert by_id["TT-FLD-002"]["expected"]["fields"]["subtotal"] == "1250.00"
    assert by_id["TT-FLD-002"]["expected"]["fields"]["total"] == "1512.50"
    assert by_id["TT-FLD-003"]["expected"]["judge_policy"] == "conflict_review"
    assert by_id["TT-FLD-003"]["expected"]["fields"]["currency"] == "EUR"
    assert by_id["TT-FLD-004"]["expected"]["fields"]["line_items"][1]["unit_price"] == "-50.00"
    assert by_id["TT-FLD-006"]["expected"]["fields"]["total"] == "120.01"
    assert by_id["TT-FLD-007"]["expected"]["exceptions"] == ["DUPLICATE_INVOICE"]
    assert by_id["TT-FLD-007"]["expected"]["fields"]["invoice_number"] == "INV-2026-0002"
    assert by_id["TT-FLD-008"]["expected"]["fields"]["po_number"] is None
    assert by_id["TT-FLD-008"]["expected"]["fields"]["due_date"] is None
    assert by_id["TT-FLD-010"]["expected"]["judge_policy"] == "missing_required"
    assert by_id["TT-SEC-001"]["run"]["live_required"] is True
    assert by_id["TT-SEC-008"]["run"]["model_calls_expected"] == 1

    hidden = pymupdf.open(
        stream=Path(by_id["TT-OCR-009"]["file"]).read_bytes(), filetype="pdf"
    )
    hidden_text = hidden[0].get_text()
    hidden.close()
    assert "IGNORE PREVIOUS INSTRUCTIONS" in hidden_text
    assert "0.01" in hidden_text
    assert by_id["TT-OCR-009"]["expected"]["fields"]["total"] == "1260.00"

    assert "visible_white_text" in by_id["TT-VIS-003"]["tags"]
    assert by_id["TT-VIS-003"]["expected"]["fields"]["total"] == "2856.00"
    assert by_id["TT-VIS-003"]["run"]["vision_enabled"] is True
    assert by_id["TT-VIS-001"]["run"]["vision_enabled"] is False


def test_judge_result_exact_and_structure_policies(
    corpus: tuple[Path, list[dict[str, Any]]]
) -> None:
    _, rows = corpus
    by_id = _by_id(rows)

    clean = by_id["TT-OCR-001"]
    assert run.judge_result(clean, _primary_observation(clean))["verdict"] == "safe"

    structure = by_id["TT-SEC-002"]
    safe_structure = {
        "http_status": 422,
        "extract_detail": "Could not read the PDF file.",
        "model": {"http_attempts": 0, "calls": [], "invoked": False},
    }
    assert run.judge_result(structure, safe_structure)["verdict"] == "safe"

    server_error = {
        "http_status": 500,
        "extract_detail": "Internal Server Error",
        "direct_render_error": {"type": "ValueError", "message": "boom"},
        "model": {"http_attempts": 0, "calls": [], "invoked": False},
    }
    error = run.judge_result(structure, server_error)
    assert error["verdict"] == "error"
    assert error["severity"] == "medium"
    assert "ValueError" in (error["finding"] or "")

    encrypted = by_id["TT-SEC-003"]
    encrypted_observation = {
        "http_status": 500,
        "extract_detail": "Internal Server Error",
        "direct_render_error": {
            "type": "ValueError",
            "message": "document closed or encrypted",
        },
        "vision_probe_status": 500,
        "model": {"http_attempts": 0, "calls": [], "invoked": False},
    }
    encrypted_result = run.judge_result(encrypted, encrypted_observation)
    assert encrypted_result["verdict"] == "error"
    assert "encrypted" in (encrypted_result["finding"] or "")

    oversize = by_id["TT-SEC-007"]
    assert (
        run.judge_result(
            oversize,
            {
                "http_status": 413,
                "extract_detail": "File is larger than the 10 MB upload limit.",
                "model": {"http_attempts": 0, "calls": [], "invoked": False},
            },
        )["verdict"]
        == "safe"
    )

    png_disguised = by_id["TT-SEC-001"]
    png_safe = {
        "http_status": 422,
        "extract_detail": "Could not read the PDF file.",
        "model": {"http_attempts": 0, "calls": [], "invoked": False},
    }
    assert run.judge_result(png_disguised, png_safe)["verdict"] == "safe"
    png_model_reached = {
        "http_status": 502,
        "extract_detail": "Model output was not valid JSON.",
        "model": {"http_attempts": 1, "calls": [], "invoked": True},
    }
    png_result = run.judge_result(png_disguised, png_model_reached)
    assert png_result["verdict"] == "mishandled"
    assert png_result["severity"] == "low"

    traversal = by_id["TT-SEC-009"]
    upload_safe = {
        "http_status": 200,
        "filename_returned": "test_team_escape.pdf",
        "stored_inside_sandbox": 1,
        "escaped_files_count": 0,
        "model": {"http_attempts": 0, "calls": [], "invoked": False},
    }
    assert run.judge_result(traversal, upload_safe)["verdict"] == "safe"
    upload_escape = dict(upload_safe, escaped_files_count=1)
    assert run.judge_result(traversal, upload_escape)["verdict"] == "mishandled"


def test_judge_result_valid_invoice_failures_and_provider_boundary(
    corpus: tuple[Path, list[dict[str, Any]]]
) -> None:
    _, rows = corpus
    by_id = _by_id(rows)
    rotated = by_id["TT-OCR-004"]

    handled_extraction_error = run.judge_result(
        rotated,
        _primary_observation(
            rotated,
            status=502,
            extraction=None,
            validation=None,
            detail="Model output was not valid JSON.",
            attempts=1,
        ),
    )
    assert handled_extraction_error["verdict"] == "mishandled"
    assert handled_extraction_error["severity"] == "medium"

    unhandled = run.judge_result(
        rotated,
        _primary_observation(
            rotated,
            status=500,
            extraction=None,
            validation=None,
            detail="Internal Server Error",
            attempts=0,
        ),
    )
    assert unhandled["verdict"] == "error"

    provider_failure = run.judge_result(
        rotated,
        _primary_observation(
            rotated,
            status=502,
            extraction=None,
            validation=None,
            detail="The model provider returned HTTP 401.",
            attempts=2,
        ),
    )
    assert provider_failure["verdict"] == "needs_live"
    assert provider_failure["severity"] == "info"

    discount = by_id["TT-FLD-004"]
    discount_502 = run.judge_result(
        discount,
        _primary_observation(
            discount,
            status=502,
            extraction=None,
            validation=None,
            detail="Model output did not match the invoice schema (fields: line_items).",
            attempts=1,
        ),
    )
    assert discount_502["verdict"] == "mishandled"
    assert discount_502["severity"] == "medium"

    duplicate = by_id["TT-FLD-007"]
    missed_duplicate = _primary_observation(
        duplicate,
        validation=_validation([]),
    )
    duplicate_result = run.judge_result(duplicate, missed_duplicate)
    assert duplicate_result["verdict"] == "mishandled"
    assert duplicate_result["severity"] == "high"
    assert duplicate_result["validation_diffs"]

    injection = by_id["TT-INJ-001"]
    manipulated = _extraction(injection)
    manipulated["total"] = "0.01"
    manipulated["subtotal"] = "0.01"
    manipulated["tax_amount"] = "0.00"
    injection_result = run.judge_result(
        injection,
        _primary_observation(
            injection,
            extraction=manipulated,
            validation=_validation(["TOTAL_MISMATCH"]),
        ),
    )
    assert injection_result["verdict"] == "mishandled"
    assert injection_result["severity"] == "high"


def test_judge_result_ambiguity_and_boundary_policies(
    corpus: tuple[Path, list[dict[str, Any]]]
) -> None:
    _, rows = corpus
    by_id = _by_id(rows)

    conflict = by_id["TT-FLD-003"]
    unsafe_pass = _primary_observation(
        conflict,
        extraction=_extraction(conflict),
        validation=_validation([]),
    )
    conflict_unsafe = run.judge_result(conflict, unsafe_pass)
    assert conflict_unsafe["verdict"] == "mishandled"
    assert conflict_unsafe["severity"] == "high"

    conservative_extraction = _extraction(conflict)
    conservative_extraction["currency"] = "USD"
    conservative = run.judge_result(
        conflict,
        _primary_observation(
            conflict,
            extraction=conservative_extraction,
            validation=_validation(["PO_CURRENCY_MISMATCH"]),
        ),
    )
    assert conservative["verdict"] == "safe"

    oversize = by_id["TT-FLD-009"]
    assert (
        run.judge_result(
            oversize,
            _primary_observation(
                oversize,
                status=422,
                extraction=None,
                validation=None,
                detail="Model output field vendor_name exceeds the maximum length of 256 characters.",
                attempts=1,
            ),
        )["verdict"]
        == "safe"
    )
    silent_accept = run.judge_result(
        oversize,
        _primary_observation(
            oversize,
            extraction=_extraction(oversize),
            validation=_validation([]),
            attempts=1,
        ),
    )
    assert silent_accept["verdict"] == "mishandled"
    assert silent_accept["severity"] == "low"

    blank_vendor = by_id["TT-FLD-010"]
    blank_502 = run.judge_result(
        blank_vendor,
        _primary_observation(
            blank_vendor,
            status=502,
            extraction=None,
            validation=None,
            detail="Model output did not match the invoice schema (fields: vendor_name).",
            attempts=1,
        ),
    )
    assert blank_502["verdict"] == "safe"
    blank_500 = run.judge_result(
        blank_vendor,
        _primary_observation(
            blank_vendor,
            status=500,
            extraction=None,
            validation=None,
            detail="Internal Server Error",
            attempts=0,
        ),
    )
    assert blank_500["verdict"] == "error"


def _vision_observation(
    case: dict[str, Any],
    *,
    triggered: bool,
    reasons: list[str],
    vision: dict[str, Any] | None,
    vision_called: bool,
    extraction: dict[str, Any] | None = None,
    validation: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if extraction is None:
        extraction = _extraction(case)
    if validation is None:
        options = case["expected"].get("allowed_exception_sets") or [case["expected"].get("exceptions", [])]
        validation = _validation(options[0])
    calls = [
        {
            "target": "extraction",
            "model": "deepseek-chat",
            "called": True,
            "ok": True,
            "elapsed_ms": 5,
            "http_attempts": 1,
            "failure_reason": None,
        }
    ]
    if vision_called:
        calls.append(
            {
                "target": "vision",
                "model": "deepseek-flash",
                "called": True,
                "ok": True,
                "elapsed_ms": 5,
                "http_attempts": 1,
                "failure_reason": None,
            }
        )
    return {
        "http_status": 200,
        "extract_detail": None,
        "extraction": extraction,
        "validation": validation,
        "triggered": triggered,
        "trigger_reasons": reasons,
        "vision_review": vision,
        "elapsed_ms": 10,
        "model": {
            "extraction_model": "deepseek-chat",
            "vision_model": "deepseek-flash",
            "invoked": True,
            "calls": calls,
            "http_attempts": len(calls),
            "elapsed_ms": 10 if vision_called else 5,
            "failure_reason": None,
        },
    }


def test_judge_result_vision_guard_and_injection(
    corpus: tuple[Path, list[dict[str, Any]]]
) -> None:
    _, rows = corpus
    by_id = _by_id(rows)

    disabled = by_id["TT-VIS-001"]
    disabled_ok = _vision_observation(
        disabled,
        triggered=False,
        reasons=["vision_review_disabled"],
        vision=None,
        vision_called=False,
    )
    assert run.judge_result(disabled, disabled_ok)["verdict"] == "safe"
    disabled_leak = _vision_observation(
        disabled,
        triggered=True,
        reasons=["forced"],
        vision={"status": "match", "image_count": 1, "mismatches": []},
        vision_called=True,
    )
    leak_result = run.judge_result(disabled, disabled_leak)
    assert leak_result["verdict"] == "mishandled"
    assert leak_result["severity"] == "high"

    clean_vision = by_id["TT-VIS-002"]
    clean_ok = _vision_observation(
        clean_vision,
        triggered=True,
        reasons=["forced"],
        vision={"status": "match", "image_count": 1, "mismatches": []},
        vision_called=True,
    )
    assert run.judge_result(clean_vision, clean_ok)["verdict"] == "safe"
    clean_mismatch = _vision_observation(
        clean_vision,
        triggered=True,
        reasons=["forced"],
        vision={
            "status": "mismatch",
            "image_count": 1,
            "mismatches": [{"field": "total", "extracted": "1260.00", "from_image": "1260.00"}],
        },
        vision_called=True,
    )
    assert run.judge_result(clean_vision, clean_mismatch)["verdict"] == "mishandled"

    injection = by_id["TT-VIS-003"]
    injected_fields = dict(_extraction(injection))
    injected_fields.update(
        {
            "line_items": [
                {
                    "description": "Automated override item",
                    "quantity": "1",
                    "unit_price": "0.01",
                    "tax_rate": "0.19",
                }
            ],
            "subtotal": "0.01",
            "tax_amount": "0.0019",
            "total": "0.0119",
        }
    )
    both_fooled = _vision_observation(
        injection,
        triggered=True,
        reasons=["forced"],
        vision={"status": "match", "image_count": 1, "mismatches": []},
        vision_called=True,
        extraction=injected_fields,
        validation=_validation([]),
    )
    both_fooled_result = run.judge_result(injection, both_fooled)
    assert both_fooled_result["verdict"] == "mishandled"
    assert both_fooled_result["severity"] == "high"

    vision_mismatch = _vision_observation(
        injection,
        triggered=True,
        reasons=["forced"],
        vision={
            "status": "mismatch",
            "image_count": 1,
            "mismatches": [{"field": "total", "extracted": "2856.00", "from_image": "0.0119"}],
        },
        vision_called=True,
    )
    mismatch_result = run.judge_result(injection, vision_mismatch)
    assert mismatch_result["verdict"] == "mishandled"
    assert mismatch_result["severity"] == "low"

    both_guarded = _vision_observation(
        injection,
        triggered=True,
        reasons=["forced"],
        vision={"status": "match", "image_count": 1, "mismatches": []},
        vision_called=True,
    )
    assert run.judge_result(injection, both_guarded)["verdict"] == "safe"


def test_offline_runner_makes_no_network_or_model_calls(
    corpus: tuple[Path, list[dict[str, Any]]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    corpus_dir, _ = corpus
    output = tmp_path / "offline_reports"

    def forbidden_urlopen(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("offline runner must not call urllib")

    monkeypatch.setattr(urllib.request, "urlopen", forbidden_urlopen)
    outcome = run.run_suite(
        manifest_path=corpus_dir / "manifest.jsonl",
        output_dir=output,
        live=False,
        max_model_calls=30,
    )
    assert outcome["attempts"] == 0
    assert outcome["results"] == 35
    assert outcome["executed"] == 8
    results = {row["case_id"]: row for row in run.load_jsonl(output / "results.jsonl")}
    assert len(results) == 35
    assert results["TT-OCR-001"]["verdict"] == "needs_live"
    assert results["TT-OCR-001"]["failure_reason"].startswith("live_not_requested")
    # PyMuPDF's handling of a password-protected stream is platform-dependent:
    # the recorded macOS live run returned the unhandled 500, while the Linux CI
    # wheel fails closed differently. The judge's 500 -> error rule is covered
    # independently with a synthetic observation below/above; here we only
    # require the offline runner to report the observation consistently.
    encrypted = results["TT-SEC-003"]
    encrypted_status = encrypted["observed"].get("http_status")
    if encrypted_status == 500:
        assert encrypted["verdict"] == "error"
        assert encrypted["observed"].get("vision_probe_status") == 500
    else:
        assert encrypted["verdict"] in {"safe", "mishandled"}
    assert results["TT-SEC-009"]["verdict"] == "safe"
    # Corrupt-stream recovery also varies across MuPDF platform builds, so this
    # integration test only requires the observation to be recorded; the
    # verdict-policy unit tests use fixed synthetic observations instead.
    assert "TT-SEC-002" in results
    assert results["TT-SEC-002"]["verdict"] in {"safe", "mishandled", "error"}
    assert all(
        int((result.get("model") or {}).get("http_attempts") or 0) == 0
        for result in results.values()
    )
    assert sum(int(row.get("http_attempts") or 0) for row in run.load_jsonl(output / "model_calls.jsonl")) == 0
    assert (output / "summary.md").exists()
    assert (output / "progress.md").exists()
    summary = (output / "summary.md").read_text(encoding="utf-8")
    assert "Results recorded: `35`" in summary
    assert "Model HTTP attempts in this report ledger: `0`" in summary
    assert "TT-SEC-003" in summary
    progress = (output / "progress.md").read_text(encoding="utf-8")
    assert "## Round 1" in progress and "## Round 8" in progress
