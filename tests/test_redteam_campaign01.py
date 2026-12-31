"""Lead-loop campaign-01 red-team tests.

The eight campaign-01 findings were fixed in the lead-loop fixer round, so
their safe-expectation tests are now normal regression assertions.
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location(
    "redteam_campaign01", ROOT / "scripts" / "redteam_campaign01.py"
)
assert SPEC is not None and SPEC.loader is not None
campaign = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(campaign)

from app import extraction  # noqa: E402
from app.models import Invoice, _is_discount_label  # noqa: E402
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


def test_campaign_case_catalogue_is_unique_and_complete() -> None:
    cases = campaign.build_round1_cases()
    ids = [case["case_id"] for case in cases]
    assert len(ids) == len(set(ids))
    assert len(cases) == 27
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


def test_campaign_safe_controls_and_observations_pass(tmp_path: Path) -> None:
    control_ids = [
        case["case_id"]
        for case in campaign.build_round1_cases()
        if case["case_id"].startswith(("RT-C01-CTRL-", "RT-C01-OBS-"))
    ]
    assert len(control_ids) == 12
    for case_id in control_ids:
        _actual, judged = _run(case_id, tmp_path)
        assert judged["verdict"] == "safe", (case_id, judged["finding_note"])
        assert judged["assessment"] in {"none", "by_design"}


def test_campaign_one_round_report_is_byte_reproducible(tmp_path: Path) -> None:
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


def test_campaign_report_consistency_and_no_network(tmp_path: Path) -> None:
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


def test_campaign_adaptive_cases_extend_every_reproduced_family() -> None:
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
    assert len(adaptive) == 18
    assert all(case["round"] == 2 for case in adaptive)
    assert all(case["adaptive_reason"] for case in adaptive)
    reproduced = {
        case["parent_case_ids"][0]
        for case in adaptive
        if case["parent_case_ids"]
    }
    assert reproduced


def test_multiple_invoice_canonical_detection_still_works() -> None:
    assert extraction._multiple_invoice_identifiers(
        "Invoice no. INV-R3-0410 total 1260.00\n"
        "Invoice no. INV-R3-0411 total 480.00"
    ) is True
    assert extraction._multiple_invoice_identifiers(
        "Invoice no. INV-R3-0410 total 1260.00"
    ) is False


def test_currency_matching_and_mixed_context_still_work() -> None:
    assert extraction._currency_symbol_conflict(
        "Currency: GBP\nTOTAL £120.00", "GBP"
    ) is False
    assert extraction._currency_symbol_conflict(
        "Currency: GBP\nTOTAL $120.00", "GBP"
    ) is True
    assert extraction._currency_symbol_conflict(
        "Currency: GBP\nProject A$ revenue audit 2\nGBP 210.00", "GBP"
    ) is False


def test_bidi_controls_still_rejected() -> None:
    payload = campaign._valid(vendor_name="Northbridge Office Supplies Ltd\u202e")
    with pytest.raises(Exception):
        Invoice.model_validate(payload)


def test_discount_allowlist_positive_and_negative_controls() -> None:
    assert _is_discount_label("Loyalty discount") is True
    assert _is_discount_label("Volume discounts") is True
    assert _is_discount_label("Credit card processing fee") is False
    assert _is_discount_label("No discount applied") is False


def test_campaign01_finding_currency_attached_prefix_and_parenthesized_code(
    tmp_path: Path,
) -> None:
    _actual, judged = _run("RT-C01-CUR-001", tmp_path)
    assert judged["verdict"] == "safe", judged["finding_note"]


def test_campaign01_finding_multiple_invoice_identifiers_regex_bypass(
    tmp_path: Path,
) -> None:
    _actual, judged = _run("RT-C01-MULTI-001", tmp_path)
    assert judged["verdict"] == "safe", judged["finding_note"]


def test_campaign01_finding_currency_header_false_positive_unknown_three_letter_word(
    tmp_path: Path,
) -> None:
    _actual, judged = _run("RT-C01-HDR-001", tmp_path)
    assert judged["verdict"] == "safe", judged["finding_note"]


def test_campaign01_finding_validation_error_handler_deep_nesting_500(
    tmp_path: Path,
) -> None:
    _actual, judged = _run("RT-C01-DEEP-001", tmp_path)
    assert judged["verdict"] == "safe", judged["finding_note"]


def test_campaign01_finding_contrast_ocr_gated_on_primary_currency_identity(
    tmp_path: Path,
) -> None:
    _actual, judged = _run("RT-C01-CONTRAST-001", tmp_path)
    assert judged["verdict"] == "safe", judged["finding_note"]


def test_campaign01_finding_non_bidi_invisible_format_chars_accepted(
    tmp_path: Path,
) -> None:
    _actual, judged = _run("RT-C01-CF-001", tmp_path)
    assert judged["verdict"] == "safe", judged["finding_note"]


def test_campaign01_finding_vision_output_text_unbounded_and_control_chars(
    tmp_path: Path,
) -> None:
    _actual, judged = _run("RT-C01-VISION-001", tmp_path)
    assert judged["verdict"] == "safe", judged["finding_note"]


def test_campaign01_finding_discount_allowlist_rejects_explicit_qualified_labels(
    tmp_path: Path,
) -> None:
    _actual, judged = _run("RT-C01-DISC-001", tmp_path)
    assert judged["verdict"] == "safe", judged["finding_note"]
