"""Replay archived red-team evidence against the current application code.

This never rewrites the original ``reports/redteam/`` evidence. It reads the
archived cases and results, re-executes every case that was previously a
``suspected_finding`` with the same local executors and safety oracles, and
writes a JSON replay summary (default: ``reports/white-team/``).

The run is local-only: ``NetworkGuard`` blocks outbound connections and the
default red-team executors mock OCR/model/vision calls.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from app.main import app
from redteam.agent import judge_case
from redteam.core import compact
from redteam.executors import ExecutionContext, NetworkGuard, execute_case


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--cases",
        default=str(ROOT / "reports" / "redteam" / "cases.jsonl"),
        help="Archived cases.jsonl to read (never modified).",
    )
    parser.add_argument(
        "--results",
        default=str(ROOT / "reports" / "redteam" / "results.jsonl"),
        help="Archived results.jsonl used to select the original evidence cases.",
    )
    parser.add_argument(
        "--output",
        default=str(ROOT / "reports" / "white-team" / "original-evidence-replay.json"),
    )
    args = parser.parse_args()

    cases = {case["case_id"]: case for case in _read_jsonl(Path(args.cases))}
    original_results = _read_jsonl(Path(args.results))
    evidence = [
        result
        for result in original_results
        if result["verdict"] == "suspected_finding"
    ]

    replay: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory() as tmp:
        sandbox = Path(tmp) / "sandbox"
        sandbox.mkdir()
        with NetworkGuard() as guard:
            with TestClient(app, raise_server_exceptions=True) as client:
                ctx = ExecutionContext(sandbox_dir=sandbox, client=client)
                for original in evidence:
                    case = cases[original["case_id"]]
                    actual = compact(execute_case(case, ctx))
                    judged = judge_case(case, actual)
                    replay.append(
                        {
                            "case_id": original["case_id"],
                            "finding_key": original["finding_key"],
                            "original_verdict": original["verdict"],
                            "new_verdict": judged["verdict"],
                            "status_code": actual.get("status_code"),
                        }
                    )
        network_attempts = guard.attempts

    by_finding: dict[str, dict[str, int]] = {}
    for item in replay:
        key = str(item["finding_key"])
        bucket = by_finding.setdefault(key, {"total": 0, "safe": 0})
        bucket["total"] += 1
        bucket["safe"] += int(item["new_verdict"] == "safe")

    summary = {
        "source_cases": args.cases,
        "source_results": args.results,
        "original_suspected_cases": len(evidence),
        "new_verdicts": dict(Counter(item["new_verdict"] for item in replay)),
        "by_finding": by_finding,
        "still_failing": [
            item["case_id"] for item in replay if item["new_verdict"] != "safe"
        ],
        "network_attempts": network_attempts,
        "cases": replay,
    }

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    print(
        f"Replayed {len(evidence)} archived evidence cases: "
        f"{summary['new_verdicts']}; still failing={summary['still_failing']}; "
        f"network attempts={network_attempts}"
    )
    print(f"Wrote {output}")
    return 1 if summary["still_failing"] or network_attempts else 0


if __name__ == "__main__":
    raise SystemExit(main())
