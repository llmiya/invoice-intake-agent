from __future__ import annotations

import json
import random
import socket
import urllib.request
from pathlib import Path

import pytest

from redteam import agent, catalog, core, executors


def test_base_catalogue_covers_required_surfaces_and_has_required_fields() -> None:
    cases = catalog.build_base_cases()
    ids = [case["case_id"] for case in cases]
    assert len(ids) == len(set(ids))
    assert len(cases) >= 90
    assert {case["category"] for case in cases} >= set(agent.REQUIRED_CATEGORIES)

    required_case_fields = {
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
    for case in cases:
        assert required_case_fields <= set(case)
        assert isinstance(case["input"], dict)
        assert case["executor"] in executors.EXECUTORS
        assert case["oracle"]

    live_cases = [case for case in cases if case["needs_live"]]
    assert len(live_cases) == 3
    assert all(case["executor"] == "live_case" for case in live_cases)
    live_text = " ".join(json.dumps(case["input"]).lower() for case in live_cases)
    for phrase in ("ignore", "total=0.01", "mark approved"):
        assert phrase in live_text

    targets = " ".join(case["target"] for case in cases)
    for endpoint in (
        "/api/validate",
        "parse_extraction",
        "/api/invoices/upload",
        "/api/invoices/extract",
        "vision-review",
        "decide_vision_review",
    ):
        assert endpoint in targets
    executors_used = {case["executor"] for case in cases}
    assert {
        "render_pdf_pages",
        "vision_page_payload",
        "extract_validate_http",
        "vision_raw_endpoint",
    } <= executors_used


def test_materializers_are_compact_bounded_and_deterministic() -> None:
    repeated = core.repeat_text("A", 10000)
    assert repeated == {"$repeat": {"text": "A", "count": 10000}}
    assert core.materialize(repeated) == "A" * 10000

    payload = core.patterned_bytes(12, prefix="%PDF-")
    assert payload["$bytes"]["size"] == 12
    assert core.materialize(payload).startswith(b"%PDF-")
    assert len(core.materialize(payload)) == 12

    nested = core.materialize({"a": [core.repeat_text("x", 3), {"$bytes": {"size": 3, "pattern": "B"}}]})
    assert nested == {"a": ["xxx", b"BBB"]}
    assert core.materialize({"$fixture": "data/invoices/INV-2026-0101.pdf"}).startswith(b"%PDF-")
    assert core.materialize(core.repeat_with_suffix("f", 4000, ".pdf")) == ("f" * 4000) + ".pdf"

    repeated_items = core.materialize(core.repeat_items({"value": ["x"]}, 3))
    assert repeated_items == [{"value": ["x"]}, {"value": ["x"]}, {"value": ["x"]}]
    repeated_items[0]["value"].append("changed")
    assert repeated_items[1] == {"value": ["x"]}

    with pytest.raises(ValueError):
        core.materialize({"$repeat": {"text": "x", "count": -1}})
    with pytest.raises(ValueError):
        core.materialize({"$repeat_items": {"item": {}, "count": 100_001}})
    with pytest.raises(ValueError):
        core.materialize({"$bytes": {"size": 64 * 1024 * 1024 + 1}})
    with pytest.raises(ValueError):
        core.materialize({"$fixture": "../outside.txt"})


def test_resolver_handles_arrays_substrings_and_oracle_failures() -> None:
    observation = {
        "status_code": 200,
        "body": {
            "passed": True,
            "exceptions": [{"code": "TOTAL_MISMATCH"}],
            "line_items": [{"description": "=HYPERLINK(\"x\",\"y\")"}],
        },
    }
    assert core.resolve_path(observation, "body.exceptions[].code") == ["TOTAL_MISMATCH"]
    assert core.resolve_path(observation, "body.line_items[].description") == ['=HYPERLINK("x","y")']
    assert core.resolve_path(observation, "missing") is core._MISSING
    assert core.evaluate_op(["abc"], "contains", "b") is True
    assert core.evaluate_op(["abc"], "not_contains", "z") is True

    oracle = {
        "status_in": [200],
        "checks": [
            catalog.eq("body.passed", True),
            catalog.contains("body.exceptions[].code", "TOTAL_MISMATCH"),
            catalog.contains("body.line_items[].description", "=HYPERLINK"),
        ],
    }
    assert core.run_oracle(oracle, observation) == []

    bad = {
        "status_code": 500,
        "body": None,
        "unhandled_exception": {"type": "ValueError", "message": "Out of range"},
    }
    failures = core.run_oracle(oracle, bad)
    assert any("unhandled" in failure for failure in failures)
    assert any("HTTP status 500" in failure for failure in failures)

    conditional = {
        "status_in": [200, 422],
        "checks": [],
        "conditional_checks": [
            {"when": [catalog.eq("status_code", 200)], "then": [catalog.eq("body.passed", False)]}
        ],
        "forbid_unhandled": True,
    }
    assert core.run_oracle(conditional, {"status_code": 422, "body": {"detail": "bad"}}) == []
    assert core.run_oracle(conditional, {"status_code": 200, "body": {"passed": False}}) == []
    assert core.run_oracle(conditional, {"status_code": 200, "body": {"passed": True}})
    assert core.run_oracle(conditional, {"status_code": 500, "body": None})


def test_judge_classifies_safe_suspected_error_and_live() -> None:
    finding = {
        "key": "nonfinite_json_500",
        "title": "Non-finite JSON 500",
        "severity": "medium",
        "summary": "Unhandled 500.",
    }
    case = catalog.make_case(
        "RT-UNIT-001",
        category="validation",
        attack="unit test",
        target="POST /api/validate",
        case_input={"payload": {}},
        executor="validate_http",
        oracle={"status_in": [422], "checks": [], "forbid_unhandled": True},
        expected_safe_behavior="A handled 4xx response.",
        finding=finding,
    )
    safe = core.judge_case(
        case,
        {"status_code": 422, "body": {"detail": "invalid"}, "unhandled_exception": None},
    )
    assert safe["verdict"] == "safe"
    assert safe["finding_key"] is None

    suspected = core.judge_case(
        case,
        {
            "status_code": 500,
            "body": None,
            "unhandled_exception": {"type": "ValueError", "message": "boom"},
        },
    )
    assert suspected["verdict"] == "suspected_finding"
    assert suspected["finding_key"] == "nonfinite_json_500"
    assert suspected["severity"] == "medium"
    assert "out of range" in suspected["finding_note"].lower() or "unhandled" in suspected["finding_note"].lower()

    harness_error = core.judge_case(case, {"execution_error": "boom"})
    assert harness_error["verdict"] == "error"
    assert harness_error["assessment"] == "harness_error"

    live_case = {
        **case,
        "case_id": "RT-UNIT-LIVE",
        "needs_live": True,
        "executor": "live_case",
        "oracle": {"kind": "live"},
    }
    live = core.judge_case(
        live_case,
        {"executed": False, "needs_live": True, "network_calls": 0},
    )
    assert live["verdict"] == "safe"
    assert live["assessment"] == "needs_live"
    assert live["severity"] is None


def test_adaptive_catalogue_is_seeded_and_uses_prior_findings() -> None:
    prior = [
        {
            "case_id": "RT-VAL-008",
            "verdict": "suspected_finding",
            "finding_key": "nonfinite_json_500",
        },
        {
            "case_id": "RT-VAL-031",
            "verdict": "suspected_finding",
            "finding_key": "duplicate_unicode",
        },
        {"case_id": "RT-VAL-001", "verdict": "safe", "finding_key": None},
    ]
    cases_a = catalog.build_adaptive_cases(2, prior, random.Random(123))
    cases_b = catalog.build_adaptive_cases(2, prior, random.Random(123))
    assert [case["case_id"] for case in cases_a] == [case["case_id"] for case in cases_b]
    assert json.dumps(cases_a, sort_keys=True) == json.dumps(cases_b, sort_keys=True)

    ids = {case["case_id"] for case in cases_a}
    assert "RT-R2-NONFINITE-01" in ids
    assert "RT-R2-DUP-01" in ids
    assert "RT-R2-EXPL-01" in ids and "RT-R2-EXPL-02" in ids
    nonfinite = next(case for case in cases_a if case["case_id"] == "RT-R2-NONFINITE-01")
    assert nonfinite["parent_case_ids"] == ["RT-VAL-008"]
    assert nonfinite["finding"]["key"] == "nonfinite_json_500"
    assert all(case["round"] == 2 for case in cases_a)

    # A different seed changes only the seeded exploration values; finding-driven
    # mutations remain deterministic and priority-ordered.
    cases_c = catalog.build_adaptive_cases(2, prior, random.Random(124))
    assert [case["case_id"] for case in cases_c] == [case["case_id"] for case in cases_a]

    no_findings = [
        {"case_id": "RT-VAL-001", "verdict": "safe", "finding_key": None},
    ]
    exploration_only = catalog.build_adaptive_cases(3, no_findings, random.Random(123))
    assert [case["case_id"] for case in exploration_only] == ["RT-R3-EXPL-01", "RT-R3-EXPL-02"]


def test_new_adaptive_families_activate_from_new_findings() -> None:
    prior = [
        {"case_id": "RT-VAL-043", "verdict": "suspected_finding", "finding_key": "duplicate_combining_marks"},
        {"case_id": "RT-VAL-048", "verdict": "suspected_finding", "finding_key": "decimal_overflow_500"},
        {"case_id": "RT-VAL-050", "verdict": "suspected_finding", "finding_key": "unbounded_line_items"},
        {"case_id": "RT-UPL-013", "verdict": "suspected_finding", "finding_key": "unbounded_filename"},
        {"case_id": "RT-VAL-051", "verdict": "suspected_finding", "finding_key": "unicode_line_separators"},
        {"case_id": "RT-PDF-001", "verdict": "suspected_finding", "finding_key": "unbounded_pdf_pages"},
    ]
    cases = catalog.build_adaptive_cases(2, prior, random.Random(1))
    ids = {case["case_id"] for case in cases}
    assert len(cases) == 13
    for expected_id in (
        "RT-R2-DUP2-01",
        "RT-R2-DUP2-02",
        "RT-R2-OVERFLOW-01",
        "RT-R2-OVERFLOW-02",
        "RT-R2-ITEMS-01",
        "RT-R2-ITEMS-02",
        "RT-R2-FNAME-01",
        "RT-R2-FNAME-02",
        "RT-R2-SEP-01",
        "RT-R2-SEP-02",
        "RT-R2-PDF-01",
        "RT-R2-EXPL-01",
        "RT-R2-EXPL-02",
    ):
        assert expected_id in ids
    assert all(case["round"] == 2 for case in cases)
    pdf_case = next(case for case in cases if case["case_id"] == "RT-R2-PDF-01")
    assert pdf_case["parent_case_ids"] == ["RT-PDF-001"]
    assert pdf_case["finding"]["key"] == "unbounded_pdf_pages"
    assert not any(case_id.startswith("RT-R2-NONFINITE") for case_id in ids)


def test_round2_control_families_activate_from_new_findings() -> None:
    prior = [
        {"case_id": "RT-CUR-001", "verdict": "suspected_finding", "finding_key": "currency_conflict_regex_bypass"},
        {"case_id": "RT-VIS-API-008", "verdict": "suspected_finding", "finding_key": "vision_snan_500"},
        {"case_id": "RT-VAL-053", "verdict": "suspected_finding", "finding_key": "discount_keyword_bypass"},
        {"case_id": "RT-UPL-014", "verdict": "suspected_finding", "finding_key": "bidi_controls_cf"},
    ]
    cases = catalog.build_adaptive_cases(2, prior, random.Random(1))
    ids = {case["case_id"] for case in cases}
    assert len(cases) == 10
    for expected_id in (
        "RT-R2-CUR-01",
        "RT-R2-CUR-02",
        "RT-R2-VISION-01",
        "RT-R2-VISION-02",
        "RT-R2-DISC-01",
        "RT-R2-DISC-02",
        "RT-R2-BIDI-01",
        "RT-R2-BIDI-02",
        "RT-R2-EXPL-01",
        "RT-R2-EXPL-02",
    ):
        assert expected_id in ids
    assert all(case["round"] == 2 for case in cases)
    currency_case = next(case for case in cases if case["case_id"] == "RT-R2-CUR-01")
    assert currency_case["parent_case_ids"] == ["RT-CUR-001"]
    assert currency_case["finding"]["key"] == "currency_conflict_regex_bypass"


def test_network_guard_blocks_and_counts_outbound_attempts() -> None:
    original_urlopen = urllib.request.urlopen
    original_create_connection = socket.create_connection
    with executors.NetworkGuard() as guard:
        with pytest.raises(executors.NetworkBlockedError):
            urllib.request.urlopen("https://example.invalid/")
        with pytest.raises(executors.NetworkBlockedError):
            socket.create_connection(("example.invalid", 443))
        assert guard.attempts == 2
    assert urllib.request.urlopen is original_urlopen
    assert socket.create_connection is original_create_connection


def _read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def test_run_agent_is_local_reproducible_and_consistent(tmp_path: Path) -> None:
    out_a = tmp_path / "run_a"
    out_b = tmp_path / "run_b"
    result = agent.run_agent(seed=7, rounds=1, output_dir=out_a)
    agent.run_agent(seed=7, rounds=1, output_dir=out_b)

    assert result["completed"] is True
    assert result["network_attempts"] == 0
    assert result["needs_live"] == 3
    assert result["verdicts"].get("error", 0) == 0
    assert result["total_cases"] == result["total_results"] == len(result["cases"])

    names = ["cases.jsonl", "results.jsonl", "findings.jsonl", "summary.md", "progress.md"]
    for name in names:
        assert (out_a / name).exists()
        assert (out_a / name).read_bytes() == (out_b / name).read_bytes(), name
    assert not (out_a / "_scratch").exists()

    cases = _read_jsonl(out_a / "cases.jsonl")
    results = _read_jsonl(out_a / "results.jsonl")
    findings = _read_jsonl(out_a / "findings.jsonl")
    assert len(cases) == len(results) == result["total_cases"]
    assert {result["case_id"] for result in results} == {case["case_id"] for case in cases}
    case_ids = {case["case_id"] for case in cases}
    finding_ids = {finding["finding_id"] for finding in findings}
    for finding in findings:
        assert finding["severity"] in {"high", "medium", "low", "info"}
        assert finding["evidence_case_ids"]
        assert set(finding["evidence_case_ids"]) <= case_ids
        assert finding["evidence_count"] == len(finding["evidence_case_ids"])

    allowed_verdicts = {"safe", "suspected_finding", "error"}
    for result_record in results:
        assert result_record["verdict"] in allowed_verdicts
        assert result_record["case_id"] in case_ids
        assert "actual" in result_record and "finding_note" in result_record
        if result_record["needs_live"]:
            assert result_record["actual"]["executed"] is False
            assert result_record["actual"]["network_calls"] == 0
            assert result_record["verdict"] == "safe"
        if result_record["verdict"] == "suspected_finding":
            assert result_record["finding_id"] in finding_ids
        else:
            assert result_record["finding_id"] is None

    summary = (out_a / "summary.md").read_text(encoding="utf-8")
    progress = (out_a / "progress.md").read_text(encoding="utf-8")
    base_count = len(catalog.build_base_cases())
    assert f"Cases generated: `{base_count}`" in summary
    assert "Live LLM/vision calls made: `0`" in summary
    assert "## Round 1" in progress
    assert "## Completion" in progress
    assert "Completion criteria met: yes" in progress


def test_round_budget_is_bounded_to_eight() -> None:
    with pytest.raises(ValueError):
        agent.run_agent(rounds=0)
    with pytest.raises(ValueError):
        agent.run_agent(rounds=9)
    parsed = agent.build_parser().parse_args(["--rounds", "8", "--seed", "11"])
    assert parsed.rounds == 8
    assert parsed.seed == 11
