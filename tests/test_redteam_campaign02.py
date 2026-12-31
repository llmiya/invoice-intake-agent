"""Lead-loop campaign-02 red-team tests.

The 13 campaign-02 findings were fixed in the campaign-02 fixer round, so the
safe-expectation tests are now normal regression assertions.
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location(
    "redteam_campaign02", ROOT / "scripts" / "redteam_campaign02.py"
)
assert SPEC is not None and SPEC.loader is not None
campaign = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(campaign)

from redteam.executors import EXECUTORS  # noqa: E402


REQUIRED_CASE_FIELDS = {
    "case_id",
    "round",
    "category",
    "attack",
    "target",
    "input",
    "expected_safe_behavior",
    "needs_live",
    "executor",
    "oracle",
}
CUSTOM_EXECUTORS = {"extract_contrast_gate", "vision_text_endpoint"}


def _cases_by_id() -> dict[str, dict]:
    return {case["case_id"]: case for case in campaign.build_round1_cases()}


def _run(case_id: str, tmp_path: Path) -> tuple[dict, dict]:
    case = _cases_by_id()[case_id]
    actual, judged, network_attempts = campaign.execute_single_case(
        case, tmp_path / case_id
    )
    assert network_attempts == 0
    return actual, judged


def _first_case_for_key(key: str) -> str:
    for case in campaign.build_round1_cases():
        if (case.get("finding") or {}).get("key") == key:
            return case["case_id"]
    raise AssertionError(f"no round-1 case for finding key {key}")


def test_campaign02_catalogue_is_unique_and_complete() -> None:
    cases = campaign.build_round1_cases()
    ids = [case["case_id"] for case in cases]
    assert len(ids) == len(set(ids))
    assert len(cases) == 41
    assert {case["category"] for case in cases} == set(campaign.CATEGORIES)
    assert not any(case["needs_live"] for case in cases)
    assert {
        (case.get("finding") or {}).get("key")
        for case in cases
        if case.get("finding")
    } == set(campaign.FINDING_KEYS)
    for case in cases:
        assert REQUIRED_CASE_FIELDS <= set(case)
        assert isinstance(case["input"], dict)
        assert case["executor"] in EXECUTORS or case["executor"] in CUSTOM_EXECUTORS
        assert case["oracle"]


def test_campaign02_safe_controls_and_observations_pass(tmp_path: Path) -> None:
    control_ids = [
        case["case_id"]
        for case in campaign.build_round1_cases()
        if case["case_id"].startswith(("RT-C02-CTRL-", "RT-C02-OBS-"))
    ]
    assert len(control_ids) == 17
    for case_id in control_ids:
        _actual, judged = _run(case_id, tmp_path)
        assert judged["verdict"] == "safe", (case_id, judged["finding_note"])
        assert judged["assessment"] in {"none", "by_design"}


def test_campaign02_one_round_report_is_byte_reproducible(tmp_path: Path) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"
    campaign.run_campaign(seed=20261231, rounds=1, output_dir=first)
    campaign.run_campaign(seed=20261231, rounds=1, output_dir=second)
    for name in (
        "cases.jsonl",
        "results.jsonl",
        "findings.jsonl",
        "summary.md",
        "progress.md",
    ):
        assert (first / name).read_bytes() == (second / name).read_bytes(), name


def test_campaign02_report_consistency_and_no_network(tmp_path: Path) -> None:
    output = tmp_path / "rounds"
    result = campaign.run_campaign(seed=20261231, rounds=1, output_dir=output)
    assert result["network_attempts"] == 0
    assert result["needs_live"] == 0
    assert result["verdicts"].get("error", 0) == 0
    assert result["total_cases"] == result["total_results"]

    cases = [
        json.loads(line)
        for line in (output / "cases.jsonl").read_text(encoding="utf-8").splitlines()
        if line
    ]
    results = [
        json.loads(line)
        for line in (output / "results.jsonl").read_text(encoding="utf-8").splitlines()
        if line
    ]
    findings = [
        json.loads(line)
        for line in (output / "findings.jsonl").read_text(encoding="utf-8").splitlines()
        if line
    ]
    assert len(cases) == len(results)
    assert len({case["case_id"] for case in cases}) == len(cases)
    suspected_keys = {
        row["finding_key"]
        for row in results
        if row["verdict"] == "suspected_finding"
    }
    assert {row["key"] for row in findings} == suspected_keys
    evidence_ids = {
        case_id for row in findings for case_id in row["evidence_case_ids"]
    }
    result_ids = {
        row["case_id"]
        for row in results
        if row["verdict"] == "suspected_finding"
    }
    assert evidence_ids == result_ids
    for finding in findings:
        assert finding["status"] == "open"
        assert finding["assessment"] == "real_risk"
        assert finding["expected_safe_behavior"]
        assert finding["observed"]
        assert finding["reproduce_command"].startswith(
            ".venv/bin/python -m pytest"
        )
    summary = (output / "summary.md").read_text(encoding="utf-8")
    assert "External network calls made: `0`" in summary
    assert "Live LLM/vision calls made: `0`" in summary
    assert "needs-live cases in this campaign: `0`" in summary
    assert "HERITAGE.md" in summary


def test_campaign02_adaptive_cases_extend_every_reproduced_family() -> None:
    import random

    first = campaign.build_round1_cases()
    prior = [
        {
            "case_id": case["case_id"],
            "round": 1,
            "finding_key": (case.get("finding") or {}).get("key"),
            "verdict": "suspected_finding" if case.get("finding") else "safe",
        }
        for case in first
    ]
    adaptive = campaign.build_adaptive_cases(2, prior, random.Random(20261231))
    ids = [case["case_id"] for case in adaptive]
    assert len(ids) == len(set(ids))
    assert len(adaptive) == 28
    assert all(case["round"] == 2 for case in adaptive)
    assert all(case["adaptive_reason"] for case in adaptive)
    assert any(case["parent_case_ids"] for case in adaptive)


@pytest.mark.parametrize(
    "key",
    [
        "multi_invoice_label_captures_prose_words",
        "duplicate_identifier_invisible_filler_bypass",
        "multi_invoice_reference_filter_incomplete",
        "currency_code_space_dollar_prefixed_bypass",
        "currency_prose_filter_asymmetry",
        "multi_invoice_numeric_title_bypass",
        "contrast_ocr_invoice_numbers_not_checked",
        "vat_inclusive_per_line_rounding_rejected",
        "currency_unknown_iso_and_spelled_header_ignored",
        "model_output_huge_integer_literal_500",
        "invisible_combining_marks_accepted",
        "vision_numeric_text_unbounded_echo",
        "multi_invoice_cross_format_same_number_false_positive",
    ],
)
def test_campaign02_finding(key: str, tmp_path: Path) -> None:
    case_id = _first_case_for_key(key)
    _actual, judged = _run(case_id, tmp_path)
    assert judged["verdict"] == "safe", judged["finding_note"]
