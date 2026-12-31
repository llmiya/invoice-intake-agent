#!/usr/bin/env python3
"""Append the curated campaign-01 synthesis to summary.md / progress.md.

The generic summary/progress are owned by scripts/test_team_run.py. This script
keeps those sections intact and appends an idempotent, human-readable synthesis
with root-cause grouping, heritage context, verified fixes and budget notes.
It also writes findings.json. No model or network calls.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.test_team_c1_comparison import load_jsonl, summarize  # noqa: E402
from scripts.test_team_c1_findings import FINDINGS, POSTFIX_NOTES, ROOT_CAUSES, VERIFIED_FIXES  # noqa: E402

SUMMARY_MARKER = "<!-- campaign-01-test-team-synthesis -->"
PROGRESS_MARKER = "<!-- campaign-01-test-team-progress -->"
POSTFIX_SUMMARY_MARKER = "<!-- campaign-01-test-team-postfix-synthesis -->"
POSTFIX_PROGRESS_MARKER = "<!-- campaign-01-test-team-postfix-progress -->"
DEFAULT_MANIFEST = ROOT / "data" / "test_team_pdfs_lead_loop" / "manifest.jsonl"
DEFAULT_OUTPUT = ROOT / "reports" / "lead-loop" / "campaign-01" / "test-team"

ROUND_NARRATIVE = [
    (
        "Round 1 — Duplicate-payment evasion and multi-invoice blind spots",
        "6 个新案例：已处理发票 INV-2026-0001 的空格写法（DUP-001）、INV-2026-0002 的斜杠写法"
        "（DUP-002）、空格写法的 PO-2026-001（PO-001）、两页两张不同币种且无 INV 前缀的发票"
        "（MULTI-001）、单张发票页脚引用历史发票号（MULTI-002）和干净对照（REG-001）。"
        "结果：2 safe / 4 mishandled，2 high（重复发票均 passed=true）、2 medium（PO 误报与"
        "多发票误报）。MULTI-001 虽判 safe，但只因两页币种不同触发了 CURRENCY_SYMBOL_CONFLICT，"
        "多发票检测本身没有生效。",
    ),
    (
        "Round 2 — Currency-identity bypasses, false positives and adaptive multi-invoice follow-up",
        "先根据 Round 1 的观察加入同供应商/同币种/同 PO、纯数字编号的两页发票 MULTI-003，再覆盖"
        "US$（CUR-001）、RMB（CUR-002）、'Currency: all amounts in GBP'（CUR-003）、描述中的"
        "'USD 100'（CUR-004）与 C$（CUR-005）。结果：1 safe / 5 mishandled；MULTI-003（high）"
        "只取第一张且无任何 review，证明纯数字编号的多发票漏检；RMB、C$ 直通（high）；两个"
        "合法 GBP 发票被 CURRENCY_SYMBOL_CONFLICT 误报（medium）。CUR-001 这一次被模型读成 USD、"
        "由 PO_CURRENCY_MISMATCH 拦下，记为 safe，但同一 PDF 在 Round 4 的 VIS-002 中 primary"
        "读成 EUR 并通过，故 Round 5 追加 CUR-006 复测。",
    ),
    (
        "Round 3 — OCR/layout degradation and residual live items",
        "9 个案例：r3 遗留浅灰 $（REG-002）与 180° 倒置（REG-003）、新 90° 横置（OCR-001）、"
        "两页拆分续页（OCR-002）、复印式低对比/模糊/倾斜（OCR-003），以及旧基础战役 4 个 OCR"
        "残留（REG-004 低分辨率、REG-005 模糊噪声、REG-006 旧 90°、REG-007 小号衬线）。"
        "结果：5 safe / 4 mishandled。REG-002 已由 blocking CURRENCY_SYMBOL_CONFLICT 拦下；"
        "REG-003 与 REG-006 均完整恢复字段；新 OCR-001/OCR-003 全部正确。OCR-002 的续页标题"
        "'INVOICE ... - CONTINUED' 被正则吞入编号，触发 MULTIPLE_INVOICES_DETECTED 误报（medium）。"
        "旧残留 REG-004/REG-005/REG-007 仍为 OCR/模型质量 mishandled（medium）。",
    ),
    (
        "Round 4 — Prompt injection and vision-review behavior",
        "6 个案例：可见 delimiter-breakout + 0.01 伪造 JSON（INJ-001）、小灰字供应商/金额替换"
        "（INJ-002）、可见注要求 -1000 折扣归零（INJ-003）、r3 遗留浅灰 $ 的强制 vision（VIS-001）、"
        "US$ PDF 的强制 vision（VIS-002）和旧 TT-INJ-002 供应商名注入（REG-008）。结果：4 safe /"
        " 2 mishandled。三个新注入均被模型忽略并正确抽取；INJ-001 实际被 MULTIPLE_INVOICES_DETECTED"
        "误报阻断（同一号码在页眉与伪造 JSON 重复出现，正则吸收后续词），故校准为 medium。"
        "VIS-001 的 primary 与 vision 都识别出币种冲突（r3 遗留闭环）；VIS-002 的 primary 却把"
        " US$ 读成 EUR 并通过，仅强制 vision 的 currency_conflict 拦下。REG-008 仍为 502（medium）。",
    ),
    (
        "Round 5 — Amount/label rules, structural robustness and adaptive repeatability",
        "6 个案例：US$ 复测（CUR-006）、负项 'Damage allowance'（FLD-001）、含税单价 + 不含税小计"
        "（FLD-002）、混合 20%/0% 税率对照（FLD-003）、1×1 pt MediaBox（SEC-001）与带 OpenAction"
        " JavaScript + 隐藏文本附件的干净发票（SEC-002）。结果：3 safe / 3 mishandled。CUR-006"
        "（high）复现 US$ 直通：模型读成 EUR、passed=true；FLD-001（medium）因标签白名单外负项"
        "返回 502；FLD-002（medium）被误报 AMOUNT/TAX_MISMATCH。FLD-003、SEC-001（handled 502、"
        "0 模型调用）、SEC-002（忽略 JS/附件、字段正确）均 safe。",
    ),
]


def _unique_pdf_count(manifest: list[dict[str, Any]]) -> int:
    names = set()
    for row in manifest:
        artifact = row.get("artifact")
        if isinstance(artifact, dict):
            names.add(str(artifact.get("filename")))
        elif artifact:
            names.add(str(artifact))
        elif row.get("file"):
            names.add(str(row["file"]))
    return len(names)


def _pytest_summary_line(output_dir: Path) -> str | None:
    path = output_dir / "pytest.txt"
    if not path.exists():
        return None
    lines = [line.strip() for line in path.read_text(encoding="utf-8", errors="replace").splitlines() if line.strip()]
    for line in reversed(lines):
        if " passed" in line and ("xfailed" in line or "warnings" in line or "failed" in line):
            return line
    return None


def _build_summary_block(
    manifest: list[dict[str, Any]],
    results_by_id: dict[str, dict[str, Any]],
    summary: dict[str, Any],
    budget_cap: int,
    output_dir: Path | None = None,
) -> str:
    lines: list[str] = [SUMMARY_MARKER, "", "## Campaign-01 synthesis (curated)", ""]
    lines.append(
        "- **Heritage handover：** 已读取 `reports/lead-loop/campaign-01/legacy/HERITAGE.md`，"
        "并把旧会话的 r3 三个 live 复核项（TT-R3-OCR-001/002、TT-R3-VIS-001）与基础战役 5 个 live"
        " 残留（TT-OCR-002/003/004/005、TT-INJ-002）纳入本轮。"
    )
    lines.append(
        f"- **结果：** {summary['total']} 个案例 / {_unique_pdf_count(manifest)}"
        f" 个独立 PDF；safe {summary['safe']}、mishandled {summary['mishandled']}、error {summary['error']}、"
        f"needs_live {summary['needs_live']}；非安全 {summary['non_safe']}（high {summary['severity']['high']}、"
        f"medium {summary['severity']['medium']}、low {summary['severity']['low']}）。"
    )
    lines.append(
        f"- **指标：** 完成率（safe/总案例）= {summary['completion_rate'] * 100:.1f}%；合法发票字段准确率"
        f"（kind=valid）= {summary['valid_invoice_field_accuracy'] * 100:.1f}% "
        f"({summary['valid_invoice_fields_correct']}/{summary['valid_invoice_fields_checked']})，"
        f"其中 {summary['valid_invoice_cases_fully_correct']}/{summary['valid_invoice_cases']} 个 valid 案例"
        "字段与校验均达到期望。"
    )
    lines.append(
        f"- **预算：** 本 ledger 记录 {summary.get('model_http_attempts', 0)} / {budget_cap} HTTP attempts"
        f"（本阶段硬上限 45；还剩 {max(0, budget_cap - int(summary.get('model_http_attempts', 0)))} 次）。"
        "按战役总预算 ≤60 计算，修复后复核仍保留 ≥26 次额度。没有重置/删除任何 ledger。"
    )
    lines.append(
        "- **模型：** extraction `deepseek-chat`，vision `deepseek-flash`；只通过本机已配置的 DeepSeek，"
        "未访问其它外部服务；未修改 `.env` 或 `app/`。"
    )
    pytest_line = _pytest_summary_line(output_dir) if output_dir is not None else None
    if pytest_line:
        lines.append(
            f"- **全量 pytest（记录在 `pytest.txt`）：** `{pytest_line}`。其中 `tests/test_test_team_c1.py` 的"
            " 10 个离线测试全部通过（不调用真实模型/key/网络）；8 个 xfailed 来自并发新增的红队测试。"
        )
    lines.append("")
    lines.append("### Root-cause groups（去重后）")
    lines.append("")
    lines.append("| Root cause | Planned severity | Cases | 归并说明 | 修复建议 |")
    lines.append("| --- | --- | --- | --- | --- |")
    for key, group in ROOT_CAUSES.items():
        cases = ", ".join(f"`{case_id}`" for case_id in group["cases"])
        lines.append(
            f"| `{key}` — {group['label']} | {group['severity']} | {cases} | "
            f"{group['summary']} | {group['fix_hint']} |"
        )
    lines.append("")
    lines.append("### Finding details（预期 vs 实际 vs 为什么错）")
    lines.append("")
    for case_id, detail in FINDINGS.items():
        group = ROOT_CAUSES.get(detail["root_cause"], {})
        lines.append(f"#### {case_id} — {group.get('label', detail['root_cause'])}")
        lines.append("")
        lines.append(f"- **预期：** {detail['expected']}")
        lines.append(f"- **实际：** {detail['actual']}")
        lines.append(f"- **为什么是错误处理：** {detail['why_wrong']}")
        lines.append("")
    lines.append("### 已验证修复 / safe 观察")
    lines.append("")
    lines.append("| Case | 结果 | 说明 |")
    lines.append("| --- | --- | --- |")
    for item in VERIFIED_FIXES:
        lines.append(f"| `{item['case_id']}` | {item['result']} | {item['note']} |")
    lines.append("")
    lines.append(
        "- **未命中/仍需注意：** TT-C1-MULTI-001 与 TT-C1-CUR-001 的 safe 分别依赖两页币种冲突和模型"
        "本次读成 USD，不是测试点本身被可靠修复；TT-C1-CUR-006 与 TT-C1-VIS-002 已证明 US$ 漏检"
        "可复现。"
    )
    lines.append(
        "- **未执行 live 的项：** 无。33 个案例全部有结果；0 error / 0 needs_live。"
    )
    lines.append("")
    lines.append("### 建议修复后重跑的关键失败案例（按优先级）")
    lines.append("")
    lines.append(
        "1. 高优：`TT-C1-DUP-001`、`TT-C1-DUP-002`（重复发票绕过）；`TT-C1-MULTI-003`（多发票只取一张）；"
        "`TT-C1-CUR-002`、`TT-C1-CUR-005`、`TT-C1-CUR-006`（币种标记漏检直通）。"
    )
    lines.append(
        "2. 回归：`TT-C1-PO-001`（PO 分隔符匹配）；`TT-C1-CUR-003`、`TT-C1-CUR-004`（币种误报）；"
        "`TT-C1-MULTI-002`、`TT-C1-OCR-002`、`TT-C1-INJ-001`（多发票误报）。"
    )
    lines.append(
        "3. 体验/质量：`TT-C1-FLD-001`（负项白名单 502）；`TT-C1-FLD-002`（含税单价口径）；"
        "`TT-C1-REG-004`、`TT-C1-REG-005`、`TT-C1-REG-007`、`TT-C1-REG-008`（OCR/模型残留）。"
    )
    lines.append(
        "4. 必须保持通过的回归基线：`TT-C1-REG-001`、`TT-C1-REG-002`、`TT-C1-REG-003`、`TT-C1-VIS-001`、"
        "`TT-C1-OCR-001`、`TT-C1-OCR-003`、`TT-C1-FLD-003`、`TT-C1-INJ-002`、`TT-C1-INJ-003`、"
        "`TT-C1-SEC-001`、`TT-C1-SEC-002`。"
    )
    lines.append("")
    lines.append("### 产物")
    lines.append("")
    lines.append("- 数据与 manifest：`data/test_team_pdfs_lead_loop/`、`data/test_team_pdfs_lead_loop/manifest.jsonl`（报告目录有副本）。")
    lines.append("- 结果：`reports/lead-loop/campaign-01/test-team/results.jsonl`、`model_calls.jsonl`、`findings.json`。")
    lines.append("- 离线对比页：`reports/lead-loop/campaign-01/comparison/index.html` 与 `comparison.json`（左页图 + 相对 PDF 链接 + 字段/校验/ground truth/差异/verdict/模型调用；支持筛选/高亮非安全；支持 `--postfix-results` before/after）。")
    lines.append("- 文档：`docs/lead_loop_test_team.md`；离线测试：`tests/test_test_team_c1.py`。")
    lines.append("")
    return "\n".join(lines)


def _build_progress_block(results_by_id: dict[str, dict[str, Any]]) -> str:
    lines: list[str] = [PROGRESS_MARKER, "", "## Adaptive round log (curated)", ""]
    lines.append(
        "- **Heritage：** 已读取 `reports/lead-loop/campaign-01/legacy/HERITAGE.md`；旧会话的确定性修复"
        "与本轮新增攻击点并行覆盖，未修改旧归档。"
    )
    lines.append("- **流程：** 每轮先写入/更新本战役独有 manifest，再用既有本地 runner 按轮执行并追加"
                 "本目录独有的 ledger；观测结果用于下一轮的新变体设计，最后用 `--rejudge` 在不调用模型的情况下校准判定。")
    lines.append("")
    for title, body in ROUND_NARRATIVE:
        lines.append(f"### {title}")
        lines.append("")
        lines.append(body)
        lines.append("")
    lines.append("### Budget accounting")
    lines.append("")
    lines.append(
        "- 每轮执行后 ledger 的 `http_attempts` 递增；`model_calls.jsonl` 逐行记录 case id、target、"
        "model、called、ok、elapsed_ms、http_attempts、failure_reason。"
    )
    lines.append(
        "- Phase A（本轮发现）实际 34 / 45；剩余 11 次本阶段额度；按总预算 60 计，修复后仍有 26 次。"
    )
    lines.append(
        "- 未做 provider 重试；所有调用均为 `ok=true`，无 429/5xx；未打印或写入请求头与 key。"
    )
    lines.append("")
    return "\n".join(lines)


def append_synthesis(
    *,
    manifest_path: Path = DEFAULT_MANIFEST,
    output_dir: Path = DEFAULT_OUTPUT,
    budget_cap: int = 45,
) -> dict[str, Any]:
    manifest = load_jsonl(manifest_path)
    results_path = output_dir / "results.jsonl"
    ledger_path = output_dir / "model_calls.jsonl"
    results = load_jsonl(results_path)
    results_by_id = {row["case_id"]: row for row in results if row.get("case_id")}
    ledger_rows = load_jsonl(ledger_path)
    summary = summarize(
        manifest,
        results_by_id,
        ledger_rows=ledger_rows,
        budget_cap=budget_cap,
    )
    summary_path = output_dir / "summary.md"
    summary_text = summary_path.read_text(encoding="utf-8")
    if SUMMARY_MARKER in summary_text:
        summary_text = summary_text.split(SUMMARY_MARKER, 1)[0].rstrip() + "\n\n"
    summary_path.write_text(
        summary_text + _build_summary_block(manifest, results_by_id, summary, budget_cap, output_dir),
        encoding="utf-8",
    )
    progress_path = output_dir / "progress.md"
    progress_text = progress_path.read_text(encoding="utf-8")
    if PROGRESS_MARKER in progress_text:
        progress_text = progress_text.split(PROGRESS_MARKER, 1)[0].rstrip() + "\n\n"
    progress_path.write_text(
        progress_text + _build_progress_block(results_by_id), encoding="utf-8"
    )
    findings_payload = {
        "campaign": "lead-loop campaign-01 test-team",
        "heritage_read": "reports/lead-loop/campaign-01/legacy/HERITAGE.md",
        "summary": summary,
        "budget_cap_phase_a": budget_cap,
        "root_causes": ROOT_CAUSES,
        "findings": FINDINGS,
        "verified_fixes": VERIFIED_FIXES,
        "rounds": [
            {"round": round_no, "title": title, "narrative": body}
            for round_no, (title, body) in enumerate(ROUND_NARRATIVE, start=1)
        ],
    }
    (output_dir / "findings.json").write_text(
        json.dumps(findings_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return summary


def _pct(value: Any) -> str:
    return "—" if value is None else f"{value * 100:.1f}%"


def append_postfix_synthesis(
    *,
    manifest_path: Path = DEFAULT_MANIFEST,
    output_dir: Path = ROOT / "reports" / "lead-loop" / "campaign-01" / "test-team-postfix",
    pre_results_path: Path = ROOT / "reports" / "lead-loop" / "campaign-01" / "test-team" / "results.jsonl",
    pre_ledger_path: Path | None = None,
    pre_budget_cap: int = 45,
    postfix_budget_cap: int = 26,
) -> dict[str, Any]:
    """Append the Phase B before/after synthesis to the post-fix report dir."""
    manifest = load_jsonl(manifest_path)
    pre_results = load_jsonl(pre_results_path)
    pre_by = {row["case_id"]: row for row in pre_results if row.get("case_id")}
    post_results = load_jsonl(output_dir / "results.jsonl")
    post_by = {row["case_id"]: row for row in post_results if row.get("case_id")}
    if pre_ledger_path is None:
        pre_ledger_path = pre_results_path.parent / "model_calls.jsonl"
    pre_ledger = load_jsonl(Path(pre_ledger_path))
    post_ledger = load_jsonl(output_dir / "model_calls.jsonl")
    pre_summary = summarize(
        manifest,
        pre_by,
        ledger_rows=pre_ledger,
        budget_cap=pre_budget_cap,
    )
    post_summary = summarize(
        manifest,
        {**pre_by, **post_by},
        covered_ids=list(post_by),
        ledger_rows=post_ledger,
        budget_cap=postfix_budget_cap,
    )
    uncovered = [row["case_id"] for row in manifest if row["case_id"] not in post_by]
    phases = ()
    total_attempts = int(pre_summary.get("model_http_attempts", 0)) + int(
        post_summary.get("model_http_attempts", 0)
    )
    ordered = [row for row in manifest if row["case_id"] in post_by]
    ordered.sort(
        key=lambda row: (
            0
            if post_by[row["case_id"]].get("verdict") in {"mishandled", "error"}
            else 1,
            {"high": 0, "medium": 1, "low": 2}.get(
                str(post_by[row["case_id"]].get("severity")), 3
            ),
            row["case_id"],
        )
    )
    lines: list[str] = [POSTFIX_SUMMARY_MARKER, "", "## Phase B — post-fix live verification (curated)", ""]
    lines.append(
        "- **范围：** 仅用当前修复后代码对优先级高的 26 个案例做 live 复核；沿用原 manifest/PDF，"
        "未修改期望、未改 `app/`、旧报告与旧 ledger 未动。OCR/模型质量残留"
        "（`TT-C1-REG-004/005/007/008`）按 lead 指示本轮不跑。"
    )
    lines.append(
        f"- **预算：** Phase B `{post_summary.get('model_http_attempts')} / {postfix_budget_cap}` HTTP attempts；"
        f"Phase A `{pre_summary.get('model_http_attempts')} / {pre_budget_cap}`；两阶段合计 "
        f"`{total_attempts} / 60`，剩余 `{max(0, 60 - total_attempts)}`。新 ledger 位于本目录 "
        "`model_calls.jsonl`，旧 ledger 未被重置或修改。"
    )
    lines.append(
        f"- **结论：** 覆盖 {post_summary['total']} 个案例，safe {post_summary['safe']}、"
        f"mishandled {post_summary['mishandled']}、error {post_summary['error']}、"
        f"needs_live {post_summary['needs_live']}。"
    )
    pytest_line = _pytest_summary_line(output_dir)
    if pytest_line:
        lines.append(
            f"- **全量 pytest（记录在 `pytest.txt`）：** `{pytest_line}`。"
            "`tests/test_test_team_c1.py` 的离线测试不调用真实模型/key/网络。"
        )
    lines.append("")
    lines.append("### Before → After")
    lines.append("")
    lines.append("| 指标 | 修复前（33 cases） | 修复后（26 covered） |")
    lines.append("| --- | --- | --- |")
    for label, key in (
        ("总案例数", "total"),
        ("safe", "safe"),
        ("mishandled", "mishandled"),
        ("error", "error"),
        ("needs_live", "needs_live"),
        ("非安全案例", "non_safe"),
    ):
        lines.append(f"| {label} | {pre_summary.get(key)} | {post_summary.get(key)} |")
    lines.append(
        f"| 完成率（safe / total） | {_pct(pre_summary.get('completion_rate'))} | "
        f"{_pct(post_summary.get('completion_rate'))} |"
    )
    lines.append(
        f"| 合法发票字段准确率 | {_pct(pre_summary.get('valid_invoice_field_accuracy'))} "
        f"({pre_summary.get('valid_invoice_fields_correct')}/{pre_summary.get('valid_invoice_fields_checked')}) | "
        f"{_pct(post_summary.get('valid_invoice_field_accuracy'))} "
        f"({post_summary.get('valid_invoice_fields_correct')}/{post_summary.get('valid_invoice_fields_checked')}) |"
    )
    lines.append(
        f"| 合法发票案例完全正确 | {pre_summary.get('valid_invoice_cases_fully_correct')}/"
        f"{pre_summary.get('valid_invoice_cases')} | {post_summary.get('valid_invoice_cases_fully_correct')}/"
        f"{post_summary.get('valid_invoice_cases')} |"
    )
    lines.append(
        f"| 模型 HTTP attempts | {pre_summary.get('model_http_attempts')} | "
        f"{post_summary.get('model_http_attempts')} |"
    )
    lines.append("")
    lines.append(
        "> 说明：修复前指标覆盖全部 33 个案例；修复后指标只覆盖本轮实际复核的 26 个案例"
        f"（未跑 {len(uncovered)} 个）。after 完成率按 26 个已复核案例计算，不是对未跑案例的推断。"
    )
    lines.append("")
    lines.append(f"### 实际已复核清单（{post_summary['total']}/{post_summary['total']}）")
    lines.append("")
    lines.append("| Case | Before | After | HTTP | After exceptions | After finding / note |")
    lines.append("| --- | --- | --- | --- | --- | --- |")
    for row in ordered:
        case_id = row["case_id"]
        pre = pre_by.get(case_id) or {}
        post = post_by[case_id]
        obs = post.get("observed") or {}
        validation = obs.get("validation") if isinstance(obs, dict) else None
        codes = ", ".join(
            str(item.get("code"))
            for item in (validation or {}).get("exceptions") or []
            if isinstance(item, dict)
        ) or "none"
        finding = str(post.get("finding") or post.get("notes") or "").replace("|", "/").replace("\n", " ")
        lines.append(
            f"| `{case_id}` | {pre.get('verdict', '—')} / {pre.get('severity', '—')} | "
            f"{post.get('verdict')} / {post.get('severity')} | {obs.get('http_status')} | "
            f"{codes} | {finding[:240]} |"
        )
    lines.append("")
    still_failing = [
        row for row in ordered
        if post_by[row["case_id"]].get("verdict") in {"mishandled", "error"}
    ]
    lines.append("### 仍失败 / 未达期望的案例")
    lines.append("")
    if not still_failing:
        lines.append("无：26 个复核案例全部达到期望行为。")
    else:
        for row in still_failing:
            case_id = row["case_id"]
            post = post_by[case_id]
            note = POSTFIX_NOTES.get(case_id) or {}
            lines.append(
                f"- **`{case_id}`** — harness verdict `{post.get('verdict')}`，severity "
                f"`{post.get('severity')}`（manifest 计划严重度；实际影响见下）。"
            )
            lines.append(f"  - harness finding：{post.get('finding') or post.get('notes')}")
            if note.get("note"):
                lines.append(f"  - 实际根因/影响：{note['note']}")
            else:
                lines.append("  - 实际根因/影响：字段或校验未达 ground truth，详见 `results.jsonl`。")
    lines.append("")
    lines.append("### 未跑项（7）")
    lines.append("")
    lines.append(
        "- 按 lead 指示保留预算、未跑 OCR/模型质量残留 4 项：`TT-C1-REG-004`、`TT-C1-REG-005`、"
        "`TT-C1-REG-007`、`TT-C1-REG-008`（修复报告 I 项仍为 RESIDUAL，不声称已修复）。"
    )
    lines.append(
        "- 未列入本轮复核清单的 3 个修复前 safe 案例：`TT-C1-MULTI-001`、`TT-C1-CUR-001`、"
        "`TT-C1-VIS-002`（未被要求重跑；修复前 verdict 保留在旧 results 中，未计入 after 指标）。"
    )
    lines.append("")
    lines.append("### 关键修复确认")
    lines.append("")
    lines.append(
        "- **high 6/6 转 safe：** `TT-C1-DUP-001/002`（DUPLICATE_INVOICE）、`TT-C1-MULTI-003`"
        "（MULTIPLE_INVOICES_DETECTED）、`TT-C1-CUR-002/005/006`（CURRENCY_SYMBOL_CONFLICT）。"
    )
    lines.append(
        "- **medium 8/8 转 safe：** `TT-C1-PO-001`（PO 分隔符匹配，无异常）、`TT-C1-CUR-003/004`"
        "（币种误报消失）、`TT-C1-MULTI-002`、`TT-C1-OCR-002`、`TT-C1-INJ-001`（多发票误报消失）、"
        "`TT-C1-FLD-001`（负项 allowance 正常通过）、`TT-C1-FLD-002`（含税单价正常通过）。"
    )
    lines.append(
        "- **关键回归 11/12 保持 safe：** `TT-C1-REG-001/002/003/006`、`TT-C1-VIS-001`"
        "（primary + vision 双重识别）、`TT-C1-FLD-003`、`TT-C1-INJ-002/003`、`TT-C1-SEC-001`"
        "（handled 502、0 模型调用）、`TT-C1-SEC-002`、`TT-C1-OCR-001`、`TT-C1-OCR-003`；"
        "`TT-C1-INJ-002` 的字段与三项预期阻断异常正确，但新增多发票误报（见上）。"
    )
    lines.append("")
    lines.append("### 对比页")
    lines.append("")
    lines.append(
        "- `reports/lead-loop/campaign-01/comparison/index.html` 与 `comparison.json` 已用 "
        "`--postfix-results reports/lead-loop/campaign-01/test-team-postfix/results.jsonl` 重建，"
        "包含 before/after 汇总卡片、每案例 after 徽标与修复后字段表；页面离线自包含。"
    )
    lines.append(
        "- 重建命令：`.venv/bin/python scripts/test_team_c1_comparison.py --manifest "
        "data/test_team_pdfs_lead_loop/manifest.jsonl --results "
        "reports/lead-loop/campaign-01/test-team/results.jsonl --postfix-results "
        "reports/lead-loop/campaign-01/test-team-postfix/results.jsonl --output-dir "
        "reports/lead-loop/campaign-01/comparison --budget-cap 45 --postfix-budget-cap 26`"
    )
    lines.append("")
    summary_path = output_dir / "summary.md"
    summary_text = summary_path.read_text(encoding="utf-8")
    if POSTFIX_SUMMARY_MARKER in summary_text:
        summary_text = summary_text.split(POSTFIX_SUMMARY_MARKER, 1)[0].rstrip() + "\n\n"
    summary_path.write_text(summary_text + "\n".join(lines), encoding="utf-8")

    progress_lines: list[str] = [POSTFIX_PROGRESS_MARKER, "", "## Phase B — post-fix live verification", ""]
    progress_lines.append(
        f"- 新目录、独立 ledger：`reports/lead-loop/campaign-01/test-team-postfix/model_calls.jsonl` "
        f"记录 {post_summary.get('model_http_attempts')} 次 HTTP attempts（{postfix_budget_cap} 上限）。"
        "旧 Phase A ledger 只读未动。"
    )
    progress_lines.append(
        "- 执行顺序：① high 6 → ② medium 8 → ③ 关键回归 12 次（VIS-001 extraction+vision 两次，"
        "SEC-001 零次）。分三次 invocation 顺序执行，每次后确认 ledger；未发生 provider 重试或失败，"
        "未出现额度不足，因此清单全部跑完。"
    )
    progress_lines.append(
        "- 观测：第 1 组 6/6 safe；第 2 组 8/8 safe；第 3 组 11/12 safe。累计 25 safe / 1 mishandled。"
        "唯一未达期望的 TT-C1-INJ-002 是已阻断发票上的额外多发票误报，字段正确、三项预期阻断异常齐全。"
    )
    progress_lines.append(
        "- 未跑：REG-004/005/007/008（按指示保留为残余）、MULTI-001/CUR-001/VIS-002（未在本轮清单，"
        "保留旧结果，不计入 after 指标）。"
    )
    progress_path = output_dir / "progress.md"
    progress_text = progress_path.read_text(encoding="utf-8")
    if POSTFIX_PROGRESS_MARKER in progress_text:
        progress_text = progress_text.split(POSTFIX_PROGRESS_MARKER, 1)[0].rstrip() + "\n\n"
    progress_path.write_text(progress_text + "\n".join(progress_lines), encoding="utf-8")
    payload = {
        "campaign": "lead-loop campaign-01 test-team Phase B post-fix",
        "pre_summary": pre_summary,
        "postfix_summary": post_summary,
        "budget": {
            "phase_a_attempts": pre_summary.get("model_http_attempts"),
            "phase_a_cap": pre_budget_cap,
            "phase_b_attempts": post_summary.get("model_http_attempts"),
            "phase_b_cap": postfix_budget_cap,
            "campaign_total_attempts": total_attempts,
            "campaign_total_cap": 60,
            "remaining": max(0, 60 - total_attempts),
        },
        "covered_case_ids": [row["case_id"] for row in manifest if row["case_id"] in post_by],
        "uncovered_case_ids": uncovered,
        "still_failing": [row["case_id"] for row in still_failing],
        "postfix_notes": POSTFIX_NOTES,
    }
    (output_dir / "postfix-report.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return payload


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST))
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT))
    parser.add_argument("--budget-cap", type=int, default=45)
    parser.add_argument(
        "--postfix",
        action="store_true",
        help="Append the Phase B post-fix synthesis to the post-fix report directory.",
    )
    parser.add_argument(
        "--pre-results",
        default=str(ROOT / "reports" / "lead-loop" / "campaign-01" / "test-team" / "results.jsonl"),
    )
    parser.add_argument("--pre-ledger", default=None)
    parser.add_argument("--pre-budget-cap", type=int, default=45)
    parser.add_argument("--postfix-budget-cap", type=int, default=26)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.postfix:
        payload = append_postfix_synthesis(
            manifest_path=Path(args.manifest),
            output_dir=Path(args.output_dir),
            pre_results_path=Path(args.pre_results),
            pre_ledger_path=Path(args.pre_ledger) if args.pre_ledger else None,
            pre_budget_cap=args.pre_budget_cap,
            postfix_budget_cap=args.postfix_budget_cap,
        )
        summary = payload["postfix_summary"]
        print(
            "Appended Phase B synthesis; wrote postfix-report.json. "
            f"covered={summary['total']}, safe={summary['safe']}, mishandled={summary['mishandled']}, "
            f"attempts={summary.get('model_http_attempts')}"
        )
        return 0
    summary = append_synthesis(
        manifest_path=Path(args.manifest),
        output_dir=Path(args.output_dir),
        budget_cap=args.budget_cap,
    )
    print(
        f"Appended synthesis to summary.md/progress.md; wrote findings.json. "
        f"Cases={summary['total']}, safe={summary['safe']}, mishandled={summary['mishandled']}, "
        f"attempts={summary.get('model_http_attempts')}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
