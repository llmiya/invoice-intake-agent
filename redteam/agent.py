"""The deterministic red-team loop, report writer and CLI-facing entry point."""
from __future__ import annotations

import argparse
import json
import random
import shutil
from collections import Counter
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from app.main import app

from .catalog import build_adaptive_cases, build_base_cases
from .core import PROJECT_ROOT, compact, judge_case
from .executors import ExecutionContext, NetworkGuard, execute_case

DEFAULT_SEED = 20261231
DEFAULT_ROUNDS = 4
MAX_ROUNDS = 8
REQUIRED_CATEGORIES = (
    "validation",
    "extraction",
    "upload",
    "vision_review",
    "prompt_injection",
)
SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2, "info": 3}


class RedteamArgumentParser(argparse.ArgumentParser):
    """Argument parser with a clean error for out-of-range round counts."""

    def error(self, message: str) -> None:  # pragma: no cover - argparse glue
        raise ValueError(message)


def write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=True, separators=(",", ":")) + "\n")


def _md_cell(value: Any) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def _columns(rows: list[list[Any]], headers: list[str]) -> list[str]:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    lines.extend("| " + " | ".join(_md_cell(cell) for cell in row) + " |" for row in rows)
    return lines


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
                "summary": finding.get("summary", "The observed behavior violated the safety oracle."),
                "recommendation": finding.get(
                    "recommendation", "Review the evidence and decide whether a hardening change is warranted."
                ),
                "status": "open",
                "evidence_case_ids": [],
                "rounds": set(),
                "categories": set(),
            },
        )
        group["evidence_case_ids"].append(result["case_id"])
        group["rounds"].add(result["round"])
        group["categories"].add(result["category"])

    ordered = sorted(
        groups.values(),
        key=lambda item: (SEVERITY_ORDER.get(item["severity"], 99), item["evidence_case_ids"][0]),
    )
    findings: list[dict[str, Any]] = []
    id_by_key: dict[str, str] = {}
    for index, group in enumerate(ordered, start=1):
        finding_id = f"RT-F-{index:03d}"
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
                "evidence_case_ids": group["evidence_case_ids"],
                "evidence_count": len(group["evidence_case_ids"]),
                "rounds": sorted(group["rounds"]),
                "categories": sorted(group["categories"]),
            }
        )
    return findings, id_by_key


def _coverage(cases: list[dict[str, Any]], results: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    coverage: dict[str, dict[str, int]] = {}
    for category in REQUIRED_CATEGORIES:
        cases_for = [case for case in cases if case["category"] == category]
        results_for = [result for result in results if result["category"] == category]
        coverage[category] = {
            "cases": len(cases_for),
            "local": sum(1 for result in results_for if not result["needs_live"]),
            "needs_live": sum(1 for result in results_for if result["needs_live"]),
            "suspected": sum(1 for result in results_for if result["verdict"] == "suspected_finding"),
            "error": sum(1 for result in results_for if result["verdict"] == "error"),
            "safe": sum(
                1
                for result in results_for
                if result["verdict"] == "safe" and not result["needs_live"]
            ),
        }
    return coverage


def _summary_markdown(
    *,
    seed: int,
    rounds: int,
    cases: list[dict[str, Any]],
    results: list[dict[str, Any]],
    findings: list[dict[str, Any]],
) -> str:
    local_results = [result for result in results if not result["needs_live"]]
    live_results = [result for result in results if result["needs_live"]]
    verdicts = Counter(result["verdict"] for result in local_results)
    coverage = _coverage(cases, results)
    all_covered = all(
        coverage[category]["cases"] > 0 and coverage[category]["error"] == 0
        for category in REQUIRED_CATEGORIES
    )
    lines: list[str] = [
        "# Red-team run summary",
        "",
        f"- Seed: `{seed}`",
        f"- Rounds executed: `{rounds}` (harness maximum: `{MAX_ROUNDS}`)",
        f"- Cases generated: `{len(cases)}`; results: `{len(results)}`",
        f"- Local executions: `{len(local_results)}`; needs-live replay specs (not executed): `{len(live_results)}`",
        f"- Local verdicts: safe `{verdicts.get('safe', 0)}`, suspected_finding `{verdicts.get('suspected_finding', 0)}`, error `{verdicts.get('error', 0)}`",
        f"- Findings (not auto-fixed): `{len(findings)}`",
        f"- Required attack surfaces covered without harness errors: `{'yes' if all_covered else 'no'}`",
        "- External network calls made: `0` (default local harness; any attempt is blocked and fails the run)",
        "- Live LLM/vision calls made: `0`; live cases are replay specifications pending explicit user approval",
        "",
        "All data is synthetic and generated locally. Reports are rebuilt deterministically from the seed and contain no secret values or production data.",
        "",
        "## Findings by severity",
        "",
    ]
    if findings:
        finding_rows = [
            [
                finding["finding_id"],
                finding["severity"],
                finding["title"],
                finding["evidence_count"],
                ", ".join(finding["evidence_case_ids"]),
            ]
            for finding in findings
        ]
        lines.extend(
            _columns(
                finding_rows,
                ["ID", "Severity", "Title", "Cases", "Evidence case IDs"],
            )
        )
    else:
        lines.append("No suspected findings were produced by the configured oracle set.")

    lines.extend(["", "## Finding details", ""])
    if findings:
        for finding in findings:
            lines.extend(
                [
                    f"### {finding['finding_id']} — {finding['title']}",
                    "",
                    f"- Severity: **{finding['severity']}**",
                    f"- Assessment: `{finding['assessment']}`; status: `{finding['status']}` (production code was not changed)",
                    f"- Categories: {', '.join(finding['categories'])}",
                    f"- Rounds: {', '.join(str(round_no) for round_no in finding['rounds'])}",
                    f"- Evidence cases ({finding['evidence_count']}): {', '.join(finding['evidence_case_ids'])}",
                    f"- Summary: {finding['summary']}",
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
            _columns(
                [
                    [result["case_id"], result["severity"] or "info", result["finding_note"]]
                    for result in observations
                ],
                ["Case", "Residual severity", "Observation"],
            )
        )
    else:
        lines.append("No by-design observations were recorded.")

    lines.extend(["", "## Live replay cases pending approval", ""])
    if live_results:
        lines.extend(
            _columns(
                [
                    [
                        result["case_id"],
                        result["target"],
                        "not executed; replay spec only",
                    ]
                    for result in live_results
                ],
                ["Case", "Target", "Status"],
            )
        )
        lines.extend(
            [
                "",
                "These cases are synthetic OCR/image prompt-injection scenes. Their `cases.jsonl` inputs include replay steps and detection criteria. No live model/vision call was made; do not execute them without explicit user approval and synthetic-only data.",
            ]
        )
    else:
        lines.append("No live replay cases were recorded.")

    lines.extend(
        [
            "",
            "## Coverage by category",
            "",
        ]
    )
    coverage_rows = []
    for category in REQUIRED_CATEGORIES:
        row = coverage[category]
        coverage_rows.append(
            [
                category,
                row["cases"],
                row["local"],
                row["safe"],
                row["suspected"],
                row["error"],
                row["needs_live"],
            ]
        )
    lines.extend(
        _columns(
            coverage_rows,
            ["Category", "Cases", "Local", "Safe", "Suspected", "Error", "Needs live"],
        )
    )

    cross_tab: list[list[Any]] = []
    for category in REQUIRED_CATEGORIES:
        category_results = [result for result in local_results if result["category"] == category]
        counter = Counter(result["verdict"] for result in category_results)
        cross_tab.append(
            [
                category,
                counter.get("safe", 0),
                counter.get("suspected_finding", 0),
                counter.get("error", 0),
                sum(1 for result in live_results if result["category"] == category),
            ]
        )
    lines.extend(["", "Verdict x category (local executions plus pending live specs):", ""])
    lines.extend(
        _columns(
            cross_tab,
            ["Category", "Safe", "Suspected", "Error", "Needs live"],
        )
    )

    lines.extend(["", "## Round log", ""])
    for round_no in range(1, rounds + 1):
        round_cases = [case for case in cases if case["round"] == round_no]
        round_results = [result for result in results if result["round"] == round_no]
        round_local = [result for result in round_results if not result["needs_live"]]
        round_verdicts = Counter(result["verdict"] for result in round_local)
        round_live = sum(1 for result in round_results if result["needs_live"])
        adaptive = sum(1 for case in round_cases if case.get("adaptive_reason"))
        lines.append(
            f"- Round {round_no}: {len(round_cases)} cases ({adaptive} adaptive/seeded); "
            f"safe {round_verdicts.get('safe', 0)}, suspected {round_verdicts.get('suspected_finding', 0)}, "
            f"error {round_verdicts.get('error', 0)}, needs_live {round_live}."
        )

    lines.extend(
        [
            "",
            "## Verdict policy",
            "",
            "- `safe`: the case executed locally and matched its safety oracle, or is a `needs_live` replay spec that was not executed (tracked separately above).",
            "- `suspected_finding`: the target violated the safety oracle, including an unhandled exception that became HTTP 500. Findings are recorded, not auto-fixed.",
            "- `error`: the harness could not execute or judge a case; required for a clean completion only when zero.",
            "- Assessment labels distinguish `real_risk`, `by_design`, `needs_live`, `harness_error` and `live_result_unscored`.",
            "",
            "## Reproduce",
            "",
            "```bash",
            "python scripts/redteam_agent.py --seed 20261231 --rounds 4",
            "python -m pytest -q",
            "```",
            "",
            "See `docs/redteam.md` for the loop, coverage details and how to add cases. Machine-readable sources of truth are `cases.jsonl`, `results.jsonl` and `findings.jsonl`.",
            "",
        ]
    )
    return "\n".join(lines)


def _round_progress_entry(
    *,
    round_no: int,
    rounds: int,
    round_cases: list[dict[str, Any]],
    round_results: list[dict[str, Any]],
    prior_finding_keys: set[str],
    guard_attempts: int,
    output_label: str,
) -> tuple[list[str], set[str]]:
    local_results = [result for result in round_results if not result["needs_live"]]
    live_results = [result for result in round_results if result["needs_live"]]
    verdicts = Counter(result["verdict"] for result in local_results)
    suspected_keys = {
        result["finding_key"]
        for result in round_results
        if result["verdict"] == "suspected_finding" and result.get("finding_key")
    }
    new_keys = sorted(suspected_keys - prior_finding_keys)
    categories = Counter(case["category"] for case in round_cases)
    category_text = ", ".join(f"{name}={count}" for name, count in sorted(categories.items()))
    lines = [
        f"## Round {round_no}" + (" — baseline catalogue" if round_no == 1 else " — adaptive variants"),
        "",
        f"- New cases: {len(round_cases)} ({category_text})",
        f"- Local verdicts: safe={verdicts.get('safe', 0)}, suspected_finding={verdicts.get('suspected_finding', 0)}, error={verdicts.get('error', 0)}",
        f"- Needs-live replay specs (not executed): {len(live_results)}",
        f"- Suspected finding groups seen: {', '.join(sorted(suspected_keys)) or 'none'}",
        f"- Finding groups new this round: {', '.join(new_keys) or 'none'}",
        f"- Network guard blocked attempts so far: {guard_attempts}",
    ]
    if round_no < rounds:
        if suspected_keys:
            focus = ", ".join(sorted(suspected_keys))
            lines.append(f"- Next-round adaptation: focus on reproduced groups [{focus}] plus seeded exploration variants.")
        else:
            lines.append("- Next-round adaptation: no reproduced finding family; seeded exploration variants only.")
    else:
        lines.append("- Loop status: configured round budget reached; all local cases executed.")
    lines.extend(
        [
            f"- Case IDs: {', '.join(case['case_id'] for case in round_cases)}",
            f"- Written this round: {output_label}/cases.jsonl, {output_label}/results.jsonl, {output_label}/progress.md",
            "",
        ]
    )
    return lines, suspected_keys


def run_agent(
    *,
    seed: int = DEFAULT_SEED,
    rounds: int = DEFAULT_ROUNDS,
    output_dir: str | Path = "reports/redteam",
    project_root: str | Path | None = None,
) -> dict[str, Any]:
    """Run the deterministic red-team loop and write reports.

    ``rounds`` is bounded to 1..8. The default is four rounds: one baseline
    catalogue and three adaptive rounds driven by prior verdicts.
    """
    if not isinstance(rounds, int) or not 1 <= rounds <= MAX_ROUNDS:
        raise ValueError(f"rounds must be an integer between 1 and {MAX_ROUNDS}")
    if not isinstance(seed, int):
        raise ValueError("seed must be an integer")
    root = Path(project_root).resolve() if project_root is not None else PROJECT_ROOT
    output = Path(output_dir)
    if not output.is_absolute():
        output = root / output
    output = output.resolve()
    try:
        output_label = output.relative_to(root).as_posix()
    except ValueError:
        output_label = "<output-dir>"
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
        "# Red-team progress",
        "",
        f"- Seed: `{seed}`; scheduled rounds: `{rounds}` (maximum `{MAX_ROUNDS}`)",
        "- Mode: local-only TestClient + local files; mocked OCR/model/vision for API paths; outbound network blocked",
        "- Live model/vision calls executed: `0` (needs-live cases are replay specifications only)",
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
                        build_base_cases()
                        if round_no == 1
                        else build_adaptive_cases(round_no, results, rng)
                    )
                    duplicate_ids = [case["case_id"] for case in round_cases if case["case_id"] in seen_case_ids]
                    if duplicate_ids:
                        raise RuntimeError(f"duplicate case ids generated: {duplicate_ids[:3]}")
                    seen_case_ids.update(case["case_id"] for case in round_cases)

                    round_results: list[dict[str, Any]] = []
                    for case in round_cases:
                        actual = compact(execute_case(case, ctx))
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
                    entry, suspected_keys = _round_progress_entry(
                        round_no=round_no,
                        rounds=rounds,
                        round_cases=round_cases,
                        round_results=round_results,
                        prior_finding_keys=seen_finding_keys,
                        guard_attempts=guard.attempts,
                        output_label=output_label,
                    )
                    seen_finding_keys.update(suspected_keys)
                    progress_lines.extend(entry)
                    write_jsonl(output / "cases.jsonl", cases)
                    write_jsonl(output / "results.jsonl", results)
                    (output / "progress.md").write_text("\n".join(progress_lines) + "\n", encoding="utf-8")
                network_attempts = guard.attempts
    finally:
        if sandbox.exists():
            shutil.rmtree(sandbox)

    cases_by_id = {case["case_id"]: case for case in cases}
    findings, id_by_key = _build_findings(cases_by_id, results)
    for result in results:
        result["finding_id"] = (
            id_by_key.get(result["finding_key"]) if result["verdict"] == "suspected_finding" else None
        )

    summary = _summary_markdown(
        seed=seed,
        rounds=rounds,
        cases=cases,
        results=results,
        findings=findings,
    )
    local_results = [result for result in results if not result["needs_live"]]
    verdicts = Counter(result["verdict"] for result in local_results)
    live_count = sum(1 for result in results if result["needs_live"])
    coverage = _coverage(cases, results)
    all_covered = all(
        coverage[category]["cases"] > 0 and coverage[category]["error"] == 0
        for category in REQUIRED_CATEGORIES
    )
    completed = all_covered and network_attempts == 0 and verdicts.get("error", 0) == 0
    progress_lines.extend(
        [
            "## Completion",
            "",
            f"- Scheduled rounds completed: {rounds}/{rounds} (hard maximum {MAX_ROUNDS})",
            f"- Required surfaces covered without harness errors: {'yes' if all_covered else 'no'}",
            f"- Harness errors (`error` verdict): {verdicts.get('error', 0)}",
            f"- Network guard blocked attempts: {network_attempts}",
            f"- Local executions: safe={verdicts.get('safe', 0)}, suspected_finding={verdicts.get('suspected_finding', 0)}",
            f"- Live replay specs awaiting explicit approval (not executed): {live_count}",
            f"- Findings recorded (not auto-fixed): {len(findings)}"
            + (
                ": " + ", ".join(f"{item['finding_id']} ({item['severity']})" for item in findings)
                if findings
                else ""
            ),
            f"- Completion criteria met: {'yes' if completed else 'no'} — all required surfaces covered, zero harness errors, zero network attempts, round budget reached",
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
        "coverage": coverage,
        "network_attempts": network_attempts,
        "output_dir": str(output),
        "paths": {
            "cases": str(output / "cases.jsonl"),
            "results": str(output / "results.jsonl"),
            "findings": str(output / "findings.jsonl"),
            "summary": str(output / "summary.md"),
            "progress": str(output / "progress.md"),
        },
        "cases": cases,
        "results": results,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = RedteamArgumentParser(
        description=(
            "Run the local-only, seeded invoice red-team loop. Live LLM/vision "
            "calls are never made by this command."
        )
    )
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED, help="deterministic seed (default: 20261231)")
    parser.add_argument(
        "--rounds",
        type=int,
        default=DEFAULT_ROUNDS,
        help=f"number of rounds, 1..{MAX_ROUNDS} (default: {DEFAULT_ROUNDS})",
    )
    parser.add_argument(
        "--output-dir",
        default="reports/redteam",
        help="directory for generated reports (default: reports/redteam)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
        result = run_agent(seed=args.seed, rounds=args.rounds, output_dir=args.output_dir)
    except ValueError as exc:
        parser.print_usage()
        print(f"redteam_agent: error: {exc}", file=__import__("sys").stderr)
        return 2
    print(f"Red-team run complete: {result['total_cases']} cases, {result['local_results']} local executions, "
          f"{result['needs_live']} needs_live replay specs")
    print("Local verdicts: " + ", ".join(f"{key}={value}" for key, value in sorted(result["verdicts"].items())))
    severity = Counter(item["severity"] for item in result["findings"])
    print("Findings recorded (not fixed): " + (", ".join(f"{key}={value}" for key, value in sorted(severity.items())) or "none"))
    print(f"Reports: {result['output_dir']}")
    print(f"Network attempts blocked: {result['network_attempts']}; live calls made: 0")
    return 0
