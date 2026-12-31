#!/usr/bin/env python3
"""Build the offline campaign-02 test-team comparison page and metrics.

Thin campaign-02 wrapper around the campaign-01 comparison builder: supplies
the campaign-02 manifest/results defaults, curated findings/root causes and
campaign-02 page context. Supports an optional post-fix results file for
before/after updates. No network or model calls.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.test_team_c1_comparison import build_comparison  # noqa: E402
from scripts.test_team_c2_findings import (  # noqa: E402
    FINDINGS,
    POSTFIX_NOTES,
    ROOT_CAUSES,
    VERIFIED_FIXES,
)

DEFAULT_MANIFEST = ROOT / "data" / "test_team_pdfs_c2" / "manifest.jsonl"
DEFAULT_RESULTS = ROOT / "reports" / "lead-loop" / "campaign-02" / "test-team" / "results.jsonl"
DEFAULT_OUTPUT = ROOT / "reports" / "lead-loop" / "campaign-02" / "comparison"
DEFAULT_PAGE_TITLE = "Invoice Intake Agent — Campaign-02 Test Team 对抗测试对比"

CONTEXT_NOTE = (
    '<div class="legacy-note"><strong>遗产上下文：</strong>campaign-02 测试 team 已读取 campaign-01 的 '
    '<code>verification/lead-verification.md</code>、<code>triage/findings.md</code>、'
    '<code>fix/fix-report.md</code>、<code>test-team/summary.md</code>、'
    '<code>test-team-postfix/summary.md</code>、<code>comparison/comparison.json</code> 与 '
    '<code>legacy/HERITAGE.md</code>，并复用/重测 4 个 OCR/模型质量残留 '
    '（TT-C1-REG-004/005/007/008 → TT-C2-REG-002/003/004/005）。全部为合成发票；模型仅通过本机配置的 '
    '<code>deepseek-chat</code>（抽取）与 <code>deepseek-flash</code>（视觉复核）调用。</div>'
)

FOOTER_REPRO = (
    '  <p>复现：<code>.venv/bin/python scripts/test_team_generate_c2.py --seed 20261231 '
    '--output-dir data/test_team_pdfs_c2 --reports-dir reports/lead-loop/campaign-02/test-team</code>；\n'
    '  运行：<code>.venv/bin/python scripts/test_team_run.py --live --manifest data/test_team_pdfs_c2/manifest.jsonl '
    '--output-dir reports/lead-loop/campaign-02/test-team --rounds 5 --max-model-calls 45</code>；\n'
    '  重建本页：<code>.venv/bin/python scripts/test_team_c2_comparison.py</code>。'
    '修复后复核可用 <code>--postfix-results &lt;post-fix results.jsonl&gt;</code> 重建 before/after。</p>'
)


def build_campaign02_comparison(
    *,
    manifest_path: Path = DEFAULT_MANIFEST,
    results_path: Path = DEFAULT_RESULTS,
    output_dir: Path = DEFAULT_OUTPUT,
    postfix_results_path: Path | None = None,
    ledger_path: Path | None = None,
    budget_cap: int | None = 45,
    postfix_ledger_path: Path | None = None,
    postfix_budget_cap: int | None = 31,
    page_title: str = DEFAULT_PAGE_TITLE,
):
    return build_comparison(
        manifest_path=manifest_path,
        results_path=results_path,
        output_dir=output_dir,
        postfix_results_path=postfix_results_path,
        ledger_path=ledger_path,
        budget_cap=budget_cap,
        postfix_ledger_path=postfix_ledger_path,
        postfix_budget_cap=postfix_budget_cap,
        findings=FINDINGS,
        root_causes=ROOT_CAUSES,
        postfix_notes=POSTFIX_NOTES,
        verified_fixes=VERIFIED_FIXES,
        context_note=CONTEXT_NOTE,
        page_title=page_title,
        footer_repro=FOOTER_REPRO,
        campaign_label="lead-loop campaign-02 test-team",
    )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST))
    parser.add_argument("--results", default=str(DEFAULT_RESULTS))
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT))
    parser.add_argument("--postfix-results", default=None)
    parser.add_argument("--postfix-ledger", default=None)
    parser.add_argument("--postfix-budget-cap", type=int, default=31)
    parser.add_argument("--ledger", default=None)
    parser.add_argument("--budget-cap", type=int, default=45)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    comparison = build_campaign02_comparison(
        manifest_path=Path(args.manifest),
        results_path=Path(args.results),
        output_dir=Path(args.output_dir),
        postfix_results_path=Path(args.postfix_results) if args.postfix_results else None,
        ledger_path=Path(args.ledger) if args.ledger else None,
        budget_cap=args.budget_cap,
        postfix_ledger_path=Path(args.postfix_ledger) if args.postfix_ledger else None,
        postfix_budget_cap=args.postfix_budget_cap,
    )
    summary = comparison["summary"]
    print(
        json.dumps(
            {
                key: summary[key]
                for key in (
                    "total",
                    "safe",
                    "mishandled",
                    "error",
                    "needs_live",
                    "non_safe",
                    "completion_rate",
                    "valid_invoice_field_accuracy",
                    "model_http_attempts",
                )
                if key in summary
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    print(f"Wrote {Path(args.output_dir) / 'index.html'} and comparison.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
