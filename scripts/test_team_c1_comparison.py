#!/usr/bin/env python3
"""Build the offline campaign-01 test-team comparison page and metrics.

Reads the manifest, the pre-fix results (and optionally a post-fix rerun results
file), renders every referenced PDF page to a local JPEG, and writes a
self-contained HTML page plus comparison.json. No network or model calls.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import shutil
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.test_team_run import compare_fields  # noqa: E402
from scripts.test_team_c1_findings import FINDINGS, POSTFIX_NOTES, ROOT_CAUSES, VERIFIED_FIXES  # noqa: E402

DEFAULT_MANIFEST = ROOT / "data" / "test_team_pdfs_lead_loop" / "manifest.jsonl"
DEFAULT_RESULTS = ROOT / "reports" / "lead-loop" / "campaign-01" / "test-team" / "results.jsonl"
DEFAULT_OUTPUT = ROOT / "reports" / "lead-loop" / "campaign-01" / "comparison"
FIELD_ORDER = [
    "invoice_number",
    "vendor_name",
    "invoice_date",
    "due_date",
    "currency",
    "po_number",
    "line_items",
    "subtotal",
    "tax_amount",
    "total",
]
SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2, "info": 3}


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _result_map(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {row["case_id"]: row for row in rows if row.get("case_id")}


def codes_of(validation: dict[str, Any] | None) -> list[str]:
    if not isinstance(validation, dict):
        return []
    return sorted(
        str(item.get("code"))
        for item in validation.get("exceptions") or []
        if isinstance(item, dict) and item.get("code")
    )


def _expected_check_count(expected: dict[str, Any]) -> int:
    total = 0
    for key, value in expected.items():
        if key == "line_items":
            expected_items = value or []
            total += 1  # row-count check
            for item in expected_items:
                if isinstance(item, dict):
                    total += len(item)
        else:
            total += 1
    return total


def valid_invoice_field_metrics(
    manifest: list[dict[str, Any]], results_by_id: dict[str, dict[str, Any]]
) -> dict[str, Any]:
    """Field accuracy over legitimate-invoice cases (kind == 'valid').

    A case that failed extraction (no 200/extraction object) scores zero on all
    of its expected field checks. Line-item count is one extra check.
    """
    total_checks = 0
    correct_checks = 0
    cases = 0
    fully_correct = 0
    for row in manifest:
        if row.get("kind") != "valid":
            continue
        cases += 1
        expected = row.get("expected", {}).get("fields") or {}
        if not expected:
            continue
        result = results_by_id.get(row["case_id"])
        checks = _expected_check_count(expected)
        total_checks += checks
        if not result:
            continue
        observed = result.get("observed") or {}
        extraction = observed.get("extraction") if isinstance(observed, dict) else None
        if observed.get("http_status") != 200 or not isinstance(extraction, dict):
            continue
        diffs = compare_fields(
            expected, extraction, row.get("expected", {}).get("field_modes") or {}
        )
        # count only real field/count checks; the synthetic "line_items" missing
        # marker is not used when extraction has a list.
        wrong = len(diffs)
        correct = max(0, checks - wrong)
        correct_checks += correct
        if wrong == 0 and not result.get("validation_diffs") and result.get("verdict") == "safe":
            fully_correct += 1
    return {
        "valid_invoice_cases": cases,
        "valid_invoice_cases_fully_correct": fully_correct,
        "valid_invoice_fields_checked": total_checks,
        "valid_invoice_fields_correct": correct_checks,
        "valid_invoice_field_accuracy": (
            round(correct_checks / total_checks, 6) if total_checks else None
        ),
    }


def summarize(
    manifest: list[dict[str, Any]],
    results_by_id: dict[str, dict[str, Any]],
    *,
    covered_ids: list[str] | None = None,
    ledger_rows: list[dict[str, Any]] | None = None,
    budget_cap: int | None = None,
) -> dict[str, Any]:
    rows = [
        row
        for row in manifest
        if row["case_id"] in results_by_id
        and (covered_ids is None or row["case_id"] in covered_ids)
    ]
    verdicts = Counter(
        results_by_id[row["case_id"]].get("verdict") for row in rows
    )
    severities = Counter(
        results_by_id[row["case_id"]].get("severity")
        for row in rows
        if results_by_id[row["case_id"]].get("verdict") in {"mishandled", "error"}
    )
    total = len(rows)
    safe = int(verdicts.get("safe", 0))
    summary: dict[str, Any] = {
        "total": total,
        "safe": safe,
        "mishandled": int(verdicts.get("mishandled", 0)),
        "error": int(verdicts.get("error", 0)),
        "needs_live": int(verdicts.get("needs_live", 0)),
        "pending": len(manifest) - total,
        "non_safe": int(verdicts.get("mishandled", 0)) + int(verdicts.get("error", 0)),
        "completion_rate": round(safe / total, 6) if total else None,
        "severity": {
            "high": int(severities.get("high", 0)),
            "medium": int(severities.get("medium", 0)),
            "low": int(severities.get("low", 0)),
        },
    }
    summary.update(valid_invoice_field_metrics(rows, results_by_id))
    if ledger_rows is not None:
        selected = set(covered_ids) if covered_ids is not None else None
        relevant = [
            row
            for row in ledger_rows
            if selected is None or row.get("case_id") in selected
        ]
        used = sum(int(row.get("http_attempts") or 0) for row in relevant)
        summary["model_http_attempts"] = used
        summary["model_invocation_rows"] = sum(1 for row in relevant if row.get("called"))
        if budget_cap is not None:
            summary["model_budget_cap"] = budget_cap
            summary["model_budget_remaining"] = max(0, budget_cap - used)
    return summary


def _fmt(value: Any) -> str:
    if value is None:
        return "—"
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def field_rows(
    expected: dict[str, Any], actual: dict[str, Any] | None, diffs: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    actual = actual if isinstance(actual, dict) else None
    has_actual = actual is not None
    diff_paths = {str(item.get("field")) for item in diffs}
    rows: list[dict[str, Any]] = []
    for key in FIELD_ORDER:
        if key not in expected:
            continue
        if key == "line_items":
            expected_items = expected.get(key) or []
            actual_items = actual.get(key) if actual else None
            items_ok = isinstance(actual_items, list)
            actual_list = actual_items if items_ok else []
            if len(expected_items) != len(actual_list) or not items_ok:
                rows.append(
                    {
                        "path": "line_items.length",
                        "expected": str(len(expected_items)),
                        "actual": str(len(actual_list)) if items_ok else "missing/invalid",
                        "mismatch": True,
                    }
                )
            for index, item in enumerate(expected_items):
                actual_item = (
                    actual_list[index]
                    if index < len(actual_list) and isinstance(actual_list[index], dict)
                    else {}
                )
                for item_key, expected_value in item.items():
                    path = f"line_items[{index}].{item_key}"
                    rows.append(
                        {
                            "path": path,
                            "expected": _fmt(expected_value),
                            "actual": _fmt(actual_item.get(item_key)),
                            "mismatch": (path in diff_paths) or not items_ok,
                        }
                    )
            if items_ok and len(actual_list) > len(expected_items):
                rows.append(
                    {
                        "path": "line_items (extra actual rows)",
                        "expected": "—",
                        "actual": json.dumps(actual_list[len(expected_items):], ensure_ascii=False),
                        "mismatch": True,
                    }
                )
        else:
            rows.append(
                {
                    "path": key,
                    "expected": _fmt(expected[key]),
                    "actual": _fmt(actual.get(key) if actual else None),
                    "mismatch": (not has_actual) or key in diff_paths,
                }
            )
    return rows


def _expected_exception_sets(expected: dict[str, Any]) -> list[list[str]]:
    allowed = expected.get("allowed_exception_sets")
    if allowed:
        return [sorted(option) for option in allowed]
    return [sorted(expected.get("exceptions") or [])]


def _render_pdf_pages(
    pdf_path: Path, case_dir: Path, *, dpi: int = 118, quality: int = 82
) -> list[str]:
    """Render every page of the original PDF into case_dir; return image names."""
    import pymupdf

    case_dir.mkdir(parents=True, exist_ok=True)
    names: list[str] = []
    document = pymupdf.open(str(pdf_path))
    try:
        for index, page in enumerate(document):
            pixmap = page.get_pixmap(dpi=dpi)
            name = f"page-{index + 1}.jpg"
            pixmap.save(str(case_dir / name), jpg_quality=quality)
            names.append(name)
    finally:
        document.close()
    return names


def _rel(path: Path, start: Path) -> str:
    return Path(os.path.relpath(path.resolve(), start.resolve())).as_posix()


def build_case_views(
    manifest: list[dict[str, Any]],
    results_by_id: dict[str, dict[str, Any]],
    *,
    output_dir: Path,
    ledger_by_case: dict[str, list[dict[str, Any]]] | None = None,
    postfix_by_id: dict[str, dict[str, Any]] | None = None,
    findings: dict[str, dict[str, Any]] | None = None,
    postfix_notes: dict[str, dict[str, str]] | None = None,
) -> list[dict[str, Any]]:
    findings = FINDINGS if findings is None else findings
    postfix_notes = POSTFIX_NOTES if postfix_notes is None else postfix_notes
    assets_root = output_dir / "assets" / "pages"
    views: list[dict[str, Any]] = []
    for row in manifest:
        case_id = row["case_id"]
        result = results_by_id.get(case_id)
        pdf_path = ROOT / row["file"]
        page_dir = assets_root / case_id
        page_names = _render_pdf_pages(pdf_path, page_dir) if pdf_path.exists() else []
        page_rel = [f"assets/pages/{case_id}/{name}" for name in page_names]
        expected = row.get("expected") or {}
        observed = (result or {}).get("observed") or {}
        extraction = observed.get("extraction") if isinstance(observed, dict) else None
        actual = extraction if isinstance(extraction, dict) else None
        diffs = (result or {}).get("diffs")
        if diffs is None:
            diffs = compare_fields(
                expected.get("fields") or {},
                actual,
                expected.get("field_modes") or {},
            )
        validation = observed.get("validation") if isinstance(observed, dict) else None
        ledger = (ledger_by_case or {}).get(case_id, [])
        model = (result or {}).get("model") or {}
        view: dict[str, Any] = {
            "case_id": case_id,
            "round": row.get("round"),
            "round_title": row.get("round_title"),
            "category": row.get("category"),
            "kind": row.get("kind"),
            "title": row.get("title"),
            "attack_point": row.get("attack_point"),
            "generation_method": row.get("generation_method"),
            "tags": row.get("tags") or [],
            "verdict": (result or {}).get("verdict", "pending"),
            "severity": (result or {}).get("severity", "info"),
            "finding": (result or {}).get("finding"),
            "finding_detail": findings.get(case_id),
            "root_cause": (findings.get(case_id) or {}).get("root_cause"),
            "notes": (result or {}).get("notes"),
            "failure_reason": (result or {}).get("failure_reason"),
            "expected_http": expected.get("http_status"),
            "http_status": observed.get("http_status"),
            "validation_status": observed.get("validation_status"),
            "expected_exception_sets": _expected_exception_sets(expected),
            "actual_exceptions": codes_of(validation),
            "validation": validation if isinstance(validation, dict) else None,
            "validation_diffs": (result or {}).get("validation_diffs") or [],
            "expected_fields": expected.get("fields") or {},
            "actual_fields": actual,
            "field_diffs": diffs,
            "field_rows": field_rows(expected.get("fields") or {}, actual, diffs),
            "model": {
                "http_attempts": int(model.get("http_attempts") or 0),
                "elapsed_ms": int(model.get("elapsed_ms") or 0),
                "calls": model.get("calls") or [],
                "failure_reason": model.get("failure_reason"),
            },
            "ledger": ledger,
            "pdf": row.get("file"),
            "pdf_rel": _rel(pdf_path, output_dir) if pdf_path.exists() else None,
            "page_images": page_rel,
            "artifact": row.get("artifact"),
            "reproduce": (row.get("reproduce") or {}).get("run"),
            "expected_behavior": expected.get("behavior"),
            "result": result,
        }
        after_result = (postfix_by_id or {}).get(case_id)
        if after_result:
            after_obs = after_result.get("observed") or {}
            after_extraction = after_obs.get("extraction") if isinstance(after_obs, dict) else None
            after_actual = after_extraction if isinstance(after_extraction, dict) else None
            after_diffs = after_result.get("diffs")
            if after_diffs is None:
                after_diffs = compare_fields(
                    expected.get("fields") or {},
                    after_actual,
                    expected.get("field_modes") or {},
                )
            after_validation = after_obs.get("validation") if isinstance(after_obs, dict) else None
            after_model = after_result.get("model") or {}
            view["after"] = {
                "verdict": after_result.get("verdict"),
                "severity": after_result.get("severity"),
                "finding": after_result.get("finding"),
                "notes": after_result.get("notes"),
                "http_status": after_obs.get("http_status"),
                "validation_status": after_obs.get("validation_status"),
                "actual_exceptions": codes_of(after_validation),
                "validation_diffs": after_result.get("validation_diffs") or [],
                "actual_fields": after_actual,
                "field_diffs": after_diffs,
                "field_rows": field_rows(expected.get("fields") or {}, after_actual, after_diffs),
                "model": {
                    "http_attempts": int(after_model.get("http_attempts") or 0),
                    "elapsed_ms": int(after_model.get("elapsed_ms") or 0),
                    "calls": after_model.get("calls") or [],
                },
                "note": postfix_notes.get(case_id),
                "result": after_result,
            }
        views.append(view)
    return views


def _e(value: Any) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def _badge(text: Any, css: str) -> str:
    return f'<span class="badge {css}">{_e(text)}</span>'


def _json_block(value: Any) -> str:
    return _e(json.dumps(value, ensure_ascii=False, indent=2))


def _field_table_html(view: dict[str, Any], rows: list[dict[str, Any]]) -> str:
    if not rows:
        return '<p class="muted">该案例没有字段级 ground truth（结构/上传类检查）。</p>'
    parts = [
        '<table class="field-table"><thead><tr><th>字段</th><th>期望（ground truth）</th>'
        "<th>实际抽取</th><th>判定</th></tr></thead><tbody>"
    ]
    for row in rows:
        css = "mismatch" if row["mismatch"] else "match"
        mark = "✗ 不一致" if row["mismatch"] else "✓"
        parts.append(
            f'<tr class="{css}"><td class="field-path">{_e(row["path"])}</td>'
            f'<td>{_e(row["expected"])}</td><td>{_e(row["actual"])}</td><td>{mark}</td></tr>'
        )
    parts.append("</tbody></table>")
    return "".join(parts)


def _validation_html(view: dict[str, Any]) -> str:
    validation = view.get("validation")
    actual_codes = ", ".join(view.get("actual_exceptions") or []) or "none"
    expected_sets = view.get("expected_exception_sets") or [[]]
    expected_text = " 或 ".join("[" + ", ".join(s) + "]" for s in expected_sets)
    if isinstance(validation, dict):
        actual_line = (
            f"passed={_e(validation.get('passed'))}, needs_review={_e(validation.get('needs_review'))}, "
            f"blocking={_e(validation.get('blocking_count'))}, warning={_e(validation.get('warning_count'))}"
        )
        codes_line = actual_codes
        status_text = f"HTTP {_e(view.get('validation_status'))}"
    else:
        actual_line = "未返回可用校验结果"
        codes_line = actual_codes if view.get("actual_exceptions") else "—"
        status_text = "—"
    parts = [
        '<div class="validation-block">',
        f'<div><strong>期望异常集合：</strong><code>{_e(expected_text)}</code></div>',
        f'<div><strong>实际异常（{_e(status_text)}）：</strong><code>{_e(codes_line)}</code>'
        f' <span class="muted">{actual_line}</span></div>',
    ]
    vdiffs = view.get("validation_diffs") or []
    if vdiffs:
        parts.append(
            f'<div class="diff-note">校验差异：<code>{_e(json.dumps(vdiffs, ensure_ascii=False))}</code></div>'
        )
    if isinstance(validation, dict) and validation.get("exceptions"):
        parts.append(
            "<details><summary>异常详情</summary><pre>"
            + _json_block(validation.get("exceptions"))
            + "</pre></details>"
        )
    parts.append("</div>")
    return "".join(parts)


def _model_html(view: dict[str, Any]) -> str:
    model = view.get("model") or {}
    calls = model.get("calls") or []
    parts = [
        f'<div class="model-summary"><strong>模型调用：</strong>HTTP attempts='
        f'<code>{int(model.get("http_attempts") or 0)}</code>，耗时 '
        f'<code>{int(model.get("elapsed_ms") or 0)} ms</code>，'
        f'调用记录 {len(calls)} 条</div>'
    ]
    rows = calls or [
        row
        for row in view.get("ledger") or []
        if not row.get("called")
    ]
    if rows:
        parts.append(
            '<table class="calls-table"><thead><tr><th>目标</th><th>模型</th><th>调用</th>'
            "<th>成功</th><th>耗时 ms</th><th>HTTP attempts</th><th>失败原因</th></tr></thead><tbody>"
        )
        for call in rows:
            parts.append(
                "<tr>"
                f"<td>{_e(call.get('target'))}</td>"
                f"<td>{_e(call.get('model'))}</td>"
                f"<td>{_e(call.get('called'))}</td>"
                f"<td>{_e(call.get('ok'))}</td>"
                f"<td>{_e(call.get('elapsed_ms'))}</td>"
                f"<td>{_e(call.get('http_attempts'))}</td>"
                f"<td class=\"reason\">{_e(call.get('failure_reason') or '')}</td>"
                "</tr>"
            )
        parts.append("</tbody></table>")
    else:
        parts.append('<div class="muted">该案例没有模型调用记录。</div>')
    return "".join(parts)


def _case_card_html(view: dict[str, Any], root_causes: dict[str, dict[str, Any]] | None = None) -> str:
    root_causes = ROOT_CAUSES if root_causes is None else root_causes
    verdict = view["verdict"]
    severity = view["severity"]
    safe = "true" if verdict == "safe" else "false"
    non_safe = verdict in {"mishandled", "error"}
    card_classes = ["case-card", f"verdict-{verdict}", f"severity-{severity}"]
    if non_safe:
        card_classes.append("non-safe")
    badges = [
        _badge(verdict, f"verdict {verdict}"),
        _badge(severity, f"sev {severity}"),
    ]
    if view.get("http_status") is not None:
        badges.append(_badge(f"HTTP {view['http_status']}", "http"))
    expected_http = view.get("expected_http")
    badges.append(_badge(f"期望 HTTP {expected_http}", "expected"))
    if view.get("after"):
        after = view["after"]
        badges.append(
            _badge(
                f"修复后：{after.get('verdict')} / {after.get('severity')} / HTTP {after.get('http_status')}",
                f"verdict {after.get('verdict')}",
            )
        )
    pages = "".join(
        f'<a class="page-link" href="{_e(view.get("pdf_rel") or "#")}" target="_blank" rel="noopener">'
        f'<img loading="lazy" src="{_e(src)}" alt="{_e(view["case_id"])} PDF page {index + 1}"></a>'
        for index, src in enumerate(view.get("page_images") or [])
    )
    if not pages:
        pages = '<div class="muted">PDF 页面图不可用</div>'
    detail = view.get("finding_detail")
    finding = ""
    if detail:
        root = root_causes.get(str(detail.get("root_cause")), {})
        finding = (
            '<div class="finding-box">'
            f'<div class="root-cause"><strong>根因组：</strong>{_e(root.get("label"))} '
            f'<code>{_e(detail.get("root_cause"))}</code></div>'
            f'<p><strong>预期：</strong>{_e(detail.get("expected"))}</p>'
            f'<p><strong>实际：</strong>{_e(detail.get("actual"))}</p>'
            f'<p><strong>为什么是错误处理：</strong>{_e(detail.get("why_wrong"))}</p>'
            f'<div class="harness-line">harness 判定：{_e(view.get("finding") or "")}</div>'
            '</div>'
        )
    elif view.get("finding"):
        finding = f'<div class="finding-box"><strong>Finding：</strong>{_e(view["finding"])}</div>'
    elif view.get("notes"):
        finding = f'<div class="notes-box"><strong>判定说明：</strong>{_e(view["notes"])}</div>'
    after_block = ""
    if view.get("after"):
        after = view["after"]
        after_block = (
            '<div class="after-box"><h4>修复后（post-fix）</h4>'
            f'<div class="after-line">HTTP <code>{_e(after.get("http_status"))}</code> · '
            f'verdict <code>{_e(after.get("verdict"))}</code> · severity <code>{_e(after.get("severity"))}</code></div>'
            f'<div class="after-line">异常集合：<code>{_e(", ".join(after.get("actual_exceptions") or []) or "none")}</code> · '
            f'字段差异数：<code>{len(after.get("field_diffs") or [])}</code> · '
            f'校验差异数：<code>{len(after.get("validation_diffs") or [])}</code></div>'
            f'<div class="after-line">Finding：{_e(after.get("finding") or after.get("notes") or "—")}</div>'
            + (
                f'<div class="after-line after-note"><strong>修复后观察（curated）：</strong>'
                f'{_e(after["note"].get("note"))}</div>'
                if isinstance(after.get("note"), dict) and after["note"].get("note")
                else ""
            )
            + f'<details><summary>修复后字段表与实际抽取</summary>{_field_table_html(view, after.get("field_rows") or [])}'
            f'<pre>{_json_block(after.get("actual_fields"))}</pre></details></div>'
        )
    reproduce = view.get("reproduce") or ""
    artifact_meta = view.get("artifact") if isinstance(view.get("artifact"), dict) else {"filename": view.get("artifact")}
    card = f"""
<article class="{_e(' '.join(card_classes))}" id="case-{_e(view['case_id'])}"
  data-case-id="{_e(view['case_id'])}" data-verdict="{_e(verdict)}" data-safe="{safe}"
  data-round="{_e(view.get('round'))}" data-category="{_e(view.get('category'))}"
  data-kind="{_e(view.get('kind'))}">
  <div class="case-grid">
    <div class="case-left">
      <div class="pdf-pages">{pages}</div>
      <a class="pdf-link" href="{_e(view.get('pdf_rel') or '#')}" target="_blank" rel="noopener">打开原始 PDF（相对链接，新窗口）</a>
      <div class="pdf-meta muted">{_e(artifact_meta.get('filename'))} · {_e(artifact_meta.get('size_bytes'))} bytes · {_e(artifact_meta.get('pages'))} page(s)</div>
    </div>
    <div class="case-right">
      <div class="case-head"><span class="case-id">{_e(view['case_id'])}</span>{''.join(badges)}</div>
      <h3>{_e(view['title'])}</h3>
      <div class="meta-line"><span class="tag">Round {_e(view.get('round'))}</span><span class="tag">{_e(view.get('category'))}</span><span class="tag">{_e(view.get('kind'))}</span></div>
      <p class="attack"><strong>攻击点 / 生成方式：</strong>{_e(view.get('attack_point'))} <span class="muted">生成方式：{_e(view.get('generation_method'))}</span></p>
      <p class="expected-behavior"><strong>期望行为：</strong>{_e(view.get('expected_behavior'))}</p>
      {finding}
      <h4>字段对比：ground truth vs 实际抽取</h4>
      {_field_table_html(view, view.get('field_rows') or [])}
      <div class="details-grid">
        <div><h4>期望字段（ground truth）</h4><pre>{_json_block(view.get('expected_fields'))}</pre></div>
        <div><h4>实际抽取字段</h4><pre>{_json_block(view.get('actual_fields'))}</pre></div>
      </div>
      <h4>校验结果与异常</h4>
      {_validation_html(view)}
      <h4>模型调用</h4>
      {_model_html(view)}
      {after_block}
      <details><summary>复现命令</summary><pre class="repro">{_e(reproduce)}</pre></details>
      <details><summary>完整结果 JSON（result record）</summary><pre>{_json_block(view.get('result'))}</pre></details>
    </div>
  </div>
</article>
"""
    return card


def _summary_cards_html(summary: dict[str, Any], label: str | None = None) -> str:
    def pct(value: Any) -> str:
        if value is None:
            return "—"
        return f"{value * 100:.1f}%"

    accuracy = summary.get("valid_invoice_field_accuracy")
    acc_text = (
        f"{pct(accuracy)} <span class=\"small\">({summary.get('valid_invoice_fields_correct')}/"
        f"{summary.get('valid_invoice_fields_checked')})</span>"
        if accuracy is not None
        else "—"
    )
    cards = [
        ("总案例数", str(summary.get("total")), "manifest 中有结果的案例"),
        ("Safe", str(summary.get("safe")), "达到期望行为"),
        ("Mishandled", str(summary.get("mishandled")), "错误抽取/校验/误判"),
        ("Error", str(summary.get("error")), "未处理 500 或 harness 错误"),
        ("Needs live", str(summary.get("needs_live")), "未测量 / 预算不足"),
        ("非安全案例", str(summary.get("non_safe")), "mishandled + error"),
        ("完成率", pct(summary.get("completion_rate")), "safe / 总案例数"),
        ("合法发票字段准确率", acc_text, "valid 类案例的期望字段检查"),
    ]
    heading = f'<h2 class="summary-heading">{_e(label)}</h2>' if label else ""
    body = "".join(
        f'<div class="stat-card"><div class="stat-value">{value}</div>'
        f'<div class="stat-label">{_e(title)}</div><div class="stat-hint">{_e(hint)}</div></div>'
        for title, value, hint in cards
    )
    return f'{heading}<div class="summary-grid">{body}</div>'


def _budget_html(summary: dict[str, Any]) -> str:
    if "model_http_attempts" not in summary:
        return ""
    cap = summary.get("model_budget_cap")
    rem = summary.get("model_budget_remaining")
    return (
        f'<span class="budget-pill">模型 HTTP attempts：{summary.get("model_http_attempts")}'
        + (f" / {cap}（剩余 {rem}）" if cap is not None else "")
        + "</span>"
    )


CSS = """
:root{--bg:#f4f6f9;--panel:#fff;--ink:#17202a;--muted:#5c6875;--line:#dde3ea;--accent:#1f4e79;--good:#176b3a;--warn:#9a5b00;--bad:#a61b1b;--high:#b42318;--med:#b25e00;--low:#5b6b7c;}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Hiragino Sans GB","Microsoft YaHei",Arial,sans-serif;font-size:14px;line-height:1.5}
.page{max-width:1400px;margin:0 auto;padding:24px 24px 64px}
header.top{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:22px 24px;margin-bottom:18px}
h1{font-size:23px;margin:0 0 6px;line-height:1.25}
.subtitle{color:var(--muted);font-size:13px;margin:2px 0}
.phase-pill{display:inline-block;background:#e8f1fa;color:#1f4e79;border-radius:999px;padding:3px 10px;font-size:12px;font-weight:600;margin-left:6px;vertical-align:middle}
.budget-pill{display:inline-block;background:#eef7ee;color:#176b3a;border-radius:999px;padding:3px 10px;font-size:12px;margin-top:8px}
.summary-heading{font-size:16px;margin:18px 0 8px}
.summary-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin-bottom:18px}
.stat-card{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:14px 16px;box-shadow:0 1px 2px rgba(16,24,40,.04)}
.stat-value{font-size:26px;font-weight:700;color:var(--accent);line-height:1.2}
.stat-label{font-size:13px;font-weight:600;margin-top:4px}
.stat-hint{font-size:11.5px;color:var(--muted);margin-top:2px}
.small{font-size:12px;font-weight:500;color:var(--muted)}
.legacy-note{background:#fff8e6;border:1px solid #f0dca8;border-radius:10px;padding:10px 14px;font-size:13px;margin-bottom:14px}
.controls{position:sticky;top:0;z-index:20;background:rgba(244,246,249,.96);backdrop-filter:blur(4px);padding:10px 0 12px;margin-bottom:8px;border-bottom:1px solid var(--line)}
.control-row{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
.control-row + .control-row{margin-top:8px}
button.filter{border:1px solid var(--line);background:#fff;border-radius:999px;padding:6px 13px;font-size:13px;cursor:pointer;color:var(--ink)}
button.filter.active{background:var(--accent);border-color:var(--accent);color:#fff}
select,input[type=search]{border:1px solid var(--line);background:#fff;border-radius:8px;padding:6px 10px;font-size:13px;color:var(--ink)}
input[type=search]{min-width:250px}
label.check{display:inline-flex;gap:6px;align-items:center;font-size:13px;color:var(--muted);cursor:pointer}
#visible-count{font-size:13px;color:var(--muted);margin-left:4px}
.round-section{margin-top:20px}
.round-section h2{font-size:17px;margin:0 0 10px;padding-bottom:6px;border-bottom:2px solid var(--line)}
.round-stats{font-size:12.5px;color:var(--muted);font-weight:400;margin-left:8px}
.case-card{background:var(--panel);border:1px solid var(--line);border-radius:14px;margin:14px 0;overflow:hidden;box-shadow:0 1px 3px rgba(16,24,40,.05)}
.case-card.non-safe{border-left:5px solid var(--bad)}
.case-card.verdict-safe{border-left:5px solid var(--good)}
.case-card.verdict-needs_live{border-left:5px solid var(--warn)}
body.highlight-on .case-card.non-safe{box-shadow:0 0 0 2px rgba(180,35,24,.28),0 2px 8px rgba(16,24,40,.08)}
.case-grid{display:grid;grid-template-columns:minmax(300px,40%) minmax(0,1fr);gap:18px;padding:16px}
.case-left{min-width:0}
.pdf-pages{display:flex;flex-direction:column;gap:10px;max-height:760px;overflow:auto;background:#eef1f5;border:1px solid var(--line);border-radius:10px;padding:10px}
.pdf-pages img{display:block;width:100%;height:auto;border:1px solid #cbd3dc;border-radius:4px;background:#fff}
.pdf-link{display:inline-block;margin-top:8px;font-size:12.5px;color:var(--accent);word-break:break-all}
.pdf-meta{font-size:11.5px;margin-top:4px;word-break:break-all}
.case-right{min-width:0}
.case-head{display:flex;flex-wrap:wrap;gap:6px;align-items:center}
.case-id{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-weight:700;font-size:14px;margin-right:2px}
.badge{display:inline-block;border-radius:999px;padding:2px 9px;font-size:11.5px;font-weight:600;border:1px solid transparent;white-space:nowrap}
.badge.verdict.safe{background:#e8f5ec;color:#176b3a;border-color:#bfe0ca}
.badge.verdict.mishandled{background:#fdebea;color:#a61b1b;border-color:#f3c1bd}
.badge.verdict.error{background:#fbe3e3;color:#7a1010;border-color:#efb0b0}
.badge.verdict.needs_live{background:#fff3df;color:#9a5b00;border-color:#f0d6a8}
.badge.sev.high{background:#a61b1b;color:#fff}
.badge.sev.medium{background:#e07a00;color:#fff}
.badge.sev.low{background:#5b6b7c;color:#fff}
.badge.sev.info{background:#e8edf3;color:#3d4a58}
.badge.http{background:#eef2f7;color:#1f4e79;border-color:#cfdae7}
.badge.expected{background:#f5f6f8;color:#5c6875;border-color:#dde3ea}
.case-right h3{font-size:16px;margin:8px 0 6px;line-height:1.35}
.case-right h4{font-size:13px;margin:14px 0 6px;color:#344250}
.meta-line{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px}
.tag{background:#eef2f7;color:#435264;border-radius:4px;padding:1px 6px;font-size:11px}
.attack,.expected-behavior{font-size:13px;margin:6px 0}
.finding-box{background:#fdebea;border:1px solid #f3c1bd;border-radius:8px;padding:9px 11px;font-size:13px;margin:9px 0;color:#6f1414}
.notes-box{background:#eef7ee;border:1px solid #c3dfcb;border-radius:8px;padding:9px 11px;font-size:13px;margin:9px 0;color:#14512c}
.after-box{background:#eef4fb;border:1px solid #c9d8ea;border-radius:8px;padding:10px 12px;margin:12px 0;font-size:13px}
.after-box h4{margin-top:2px}
.after-line{margin:3px 0}
table{border-collapse:collapse;width:100%;font-size:12px}
th,td{border:1px solid var(--line);padding:2px 7px;text-align:left;vertical-align:top;word-break:break-word}
th{background:#f4f6f9;font-weight:600;color:#3d4a58;position:sticky;top:0}
.field-table tr.mismatch td{background:#fff1ef}
.field-table tr.mismatch td:last-child{color:#a61b1b;font-weight:700;white-space:nowrap}
.field-table tr.match td:last-child{color:#176b3a}
.field-path{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:11.5px;white-space:nowrap}
.details-grid{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:8px}
pre{background:#0f1722;color:#e6edf6;border-radius:8px;padding:10px;font-size:11.5px;line-height:1.45;overflow:auto;max-height:340px;margin:6px 0;white-space:pre-wrap;word-break:break-word}
pre.repro{background:#eef2f7;color:#1f2c3a;border:1px solid var(--line);white-space:pre-wrap}
.validation-block{background:#f7f9fc;border:1px solid var(--line);border-radius:8px;padding:9px 11px;font-size:12.5px}
.validation-block>div{margin:3px 0}
.diff-note code{word-break:break-word;font-size:11.5px}
code{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:0.95em;background:#eef2f7;padding:1px 4px;border-radius:4px}
.model-summary{font-size:12.5px}
.calls-table{font-size:11.5px;margin-top:5px}
.calls-table .reason{max-width:250px}
details{margin:7px 0;font-size:12.5px}
summary{cursor:pointer;color:var(--accent);font-weight:600}
.muted{color:var(--muted)}
.hidden{display:none !important}
.compare-strip{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin:6px 0 14px}
.compare-strip>div{background:#eef4fb;border:1px solid #c9d8ea;border-radius:10px;padding:9px 12px;display:flex;flex-direction:column;gap:2px}
.cs-label{font-size:11.5px;color:var(--muted);font-weight:600}
.cs-value{font-size:17px;font-weight:700;color:#1f4e79}
.cs-extra{font-size:11.5px;color:var(--muted)}
.after-note{background:#fff8e6;border:1px solid #f0dca8;border-radius:6px;padding:6px 8px;color:#5c4700}
footer{margin-top:28px;color:var(--muted);font-size:12px;border-top:1px solid var(--line);padding-top:14px}
@media (max-width:1100px){.case-grid{grid-template-columns:1fr}.summary-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.details-grid{grid-template-columns:1fr}.pdf-pages{max-height:560px}}
@media print{.controls{display:none}.case-grid{grid-template-columns:minmax(240px,38%) minmax(0,1fr)}.case-card{break-inside:avoid}}
"""

JS = """
(function(){
  const state={verdict:'all',round:'all',category:'all',kind:'all',q:''};
  const cards=Array.from(document.querySelectorAll('.case-card'));
  const visibleCount=document.getElementById('visible-count');
  const highlight=document.getElementById('highlight-non-safe');
  function apply(){
    let visible=0;
    cards.forEach(card=>{
      const d=card.dataset;
      let okV=true;
      if(state.verdict==='non-safe') okV=d.safe==='false';
      else if(state.verdict==='safe') okV=d.safe==='true';
      else if(state.verdict!=='all') okV=d.verdict===state.verdict;
      const okR=state.round==='all'||d.round===state.round;
      const okC=state.category==='all'||d.category===state.category;
      const okK=state.kind==='all'||d.kind===state.kind;
      const okQ=!state.q||card.innerText.toLowerCase().includes(state.q);
      const show=okV&&okR&&okC&&okK&&okQ;
      card.classList.toggle('hidden',!show);
      if(show) visible++;
    });
    document.querySelectorAll('.round-section').forEach(sec=>{
      const any=Array.from(sec.querySelectorAll('.case-card')).some(c=>!c.classList.contains('hidden'));
      sec.classList.toggle('hidden',!any);
    });
    if(visibleCount) visibleCount.textContent=String(visible);
  }
  document.querySelectorAll('button.filter').forEach(btn=>{
    btn.addEventListener('click',()=>{
      document.querySelectorAll('button.filter').forEach(b=>b.classList.remove('active'));
      btn.classList.add('active');
      state.verdict=btn.dataset.filter;
      apply();
    });
  });
  document.getElementById('round-filter').addEventListener('change',e=>{state.round=e.target.value;apply();});
  document.getElementById('category-filter').addEventListener('change',e=>{state.category=e.target.value;apply();});
  document.getElementById('kind-filter').addEventListener('change',e=>{state.kind=e.target.value;apply();});
  document.getElementById('search').addEventListener('input',e=>{state.q=e.target.value.toLowerCase();apply();});
  highlight.addEventListener('change',()=>{document.body.classList.toggle('highlight-on',highlight.checked);});
  apply();
})();
"""


def build_html(
    manifest: list[dict[str, Any]],
    views: list[dict[str, Any]],
    summary: dict[str, Any],
    *,
    postfix_summary: dict[str, Any] | None,
    postfix_coverage: int,
    pre_summary: dict[str, Any] | None = None,
    generated_at: str = "",
    manifest_path: Path = DEFAULT_MANIFEST,
    results_path: Path = DEFAULT_RESULTS,
    postfix_path: Path | None = None,
    root_causes: dict[str, dict[str, Any]] | None = None,
    title: str = "Invoice Intake Agent — Campaign-01 Test Team 对抗测试对比",
    legacy_html: str | None = None,
    footer_repro: str | None = None,
) -> str:
    root_causes = ROOT_CAUSES if root_causes is None else root_causes
    by_round: dict[int, list[dict[str, Any]]] = {}
    for view in views:
        by_round.setdefault(int(view.get("round") or 0), []).append(view)
    for round_views in by_round.values():
        round_views.sort(
            key=lambda v: (
                0 if v["verdict"] in {"mishandled", "error"} else 1,
                SEVERITY_ORDER.get(v["severity"], 9),
                v["case_id"],
            )
        )
    round_titles = {int(row["round"]): row.get("round_title") for row in manifest}
    sections = []
    for round_no in sorted(by_round):
        rviews = by_round[round_no]
        counts = Counter(v["verdict"] for v in rviews)
        non_safe = sum(1 for v in rviews if v["verdict"] in {"mishandled", "error"})
        sections.append(
            f'<section class="round-section" data-round="{round_no}">'
            f'<h2>Round {round_no} — {_e(round_titles.get(round_no) or "")}'
            f'<span class="round-stats">{len(rviews)} cases · safe {counts.get("safe", 0)} · '
            f'mishandled {counts.get("mishandled", 0)} · error {counts.get("error", 0)} · '
            f'needs_live {counts.get("needs_live", 0)} · non-safe {non_safe}</span></h2>'
            + "".join(_case_card_html(v, root_causes) for v in rviews)
            + "</section>"
        )
    rounds = sorted({int(v.get("round") or 0) for v in views})
    categories = sorted({str(v.get("category")) for v in views})
    kinds = sorted({str(v.get("kind")) for v in views})
    round_options = "".join(
        f'<option value="{r}">Round {r}</option>' for r in rounds
    )
    category_options = "".join(
        f'<option value="{_e(c)}">{_e(c)}</option>' for c in categories
    )
    kind_options = "".join(
        f'<option value="{_e(k)}">{_e(k)}</option>' for k in kinds
    )
    phase_label = "PRE-FIX（修复前）" if not postfix_summary else "PRE-FIX → POST-FIX（修复前后）"
    postfix_html = ""
    compare_strip = ""
    if postfix_summary:
        postfix_html = _summary_cards_html(
            postfix_summary, f"修复后（post-fix，已覆盖 {postfix_coverage} 个案例）"
        ) + f'<div>{_budget_html(postfix_summary)}<span class="muted small">（Phase B 独立 ledger）</span></div>'
        if pre_summary:
            def _pct(value: Any) -> str:
                return "—" if value is None else f"{value * 100:.1f}%"
            pre_acc = pre_summary.get("valid_invoice_field_accuracy")
            post_acc = postfix_summary.get("valid_invoice_field_accuracy")
            compare_strip = (
                '<div class="compare-strip">'
                f'<div><span class="cs-label">完成率（Before → After）</span>'
                f'<span class="cs-value">{_pct(pre_summary.get("completion_rate"))} → {_pct(postfix_summary.get("completion_rate"))}</span></div>'
                f'<div><span class="cs-label">合法发票字段准确率（Before → After）</span>'
                f'<span class="cs-value">{_pct(pre_acc)} → {_pct(post_acc)}</span>'
                f'<span class="cs-extra">after: {postfix_summary.get("valid_invoice_fields_correct")}/{postfix_summary.get("valid_invoice_fields_checked")}</span></div>'
                f'<div><span class="cs-label">非安全案例（Before → After）</span>'
                f'<span class="cs-value">{pre_summary.get("non_safe")} → {postfix_summary.get("non_safe")}</span></div>'
                f'<div><span class="cs-label">覆盖范围</span>'
                f'<span class="cs-value">{postfix_coverage} / {len(manifest)} cases</span>'
                f'<span class="cs-extra">after 指标按已复核案例计算；未覆盖 {len(manifest) - postfix_coverage} 个</span></div>'
                '</div>'
            )
    legacy = legacy_html if legacy_html is not None else (
        '<div class="legacy-note"><strong>遗产上下文：</strong>本战役已读取 '
        '<code>reports/lead-loop/campaign-01/legacy/HERITAGE.md</code>，并优先纳入旧基础战役 5 个 '
        'live 残留（TT-OCR-002/003/004/005、TT-INJ-002）及 r3 的 3 个 live 复核项'
        '（TT-R3-OCR-001、TT-R3-OCR-002、TT-R3-VIS-001）。全部为合成发票；模型仅通过本机配置的 '
        '<code>deepseek-chat</code>（抽取）与 <code>deepseek-flash</code>（视觉复核）调用。</div>'
    )
    top = f"""
<header class="top">
  <h1>{_e(title)} <span class="phase-pill">{_e(phase_label)}</span></h1>
  <p class="subtitle">生成的对比页（离线可开）：左侧为真实 PDF 渲染的原始页面图，右侧为抽取字段、校验结果、ground truth、差异、HTTP 状态、verdict/severity 与模型调用。</p>
  <p class="subtitle">generated_at (UTC)：<code>{_e(generated_at)}</code> · manifest：<code>{_e(_rel(manifest_path, ROOT))}</code> · results：<code>{_e(_rel(results_path, ROOT))}</code>{f' · post-fix results：<code>{_e(_rel(postfix_path, ROOT))}</code>' if postfix_path else ''}</p>
  {_budget_html(summary)}
  <p class="subtitle">计算口径：完成率 = safe / 总案例数（合法发票 200 + 关键字段正确；恶意/冲突样本按期望被记入 review 或安全拦截）；合法发票字段准确率 = kind 为 <code>valid</code> 的合法发票案例的期望字段检查正确数 / 检查总数（每个案例含 1 项行项目行数检查；抽不出时该案例所有字段计 0）。</p>
</header>
{legacy}
{_summary_cards_html(summary, "修复前（pre-fix）汇总")}
{compare_strip}
{postfix_html}
<div class="controls">
  <div class="control-row">
    <button class="filter active" data-filter="all">全部案例</button>
    <button class="filter" data-filter="non-safe">仅非安全（mishandled/error）</button>
    <button class="filter" data-filter="safe">仅 safe</button>
    <label class="check"><input type="checkbox" id="highlight-non-safe" checked> 高亮非安全案例</label>
    <span id="visible-count"></span>
  </div>
  <div class="control-row">
    <select id="round-filter" aria-label="按轮次筛选"><option value="all">全部轮次</option>{round_options}</select>
    <select id="category-filter" aria-label="按类别筛选"><option value="all">全部类别</option>{category_options}</select>
    <select id="kind-filter" aria-label="按案例类型筛选"><option value="all">全部类型</option>{kind_options}</select>
    <input type="search" id="search" placeholder="搜索 case id / 标题 / finding / 描述" aria-label="搜索案例">
  </div>
</div>
"""
    footer = f"""
<footer>
  <p>定义：safe = 达到期望行为；mishandled = 合法发票被错误抽取/误判，或恶意/冲突输入未被期望方式拦截；error = 未处理 HTTP 500 或 harness 错误；needs_live = 未测量。高严重度 = 直通的不安全接受（例如重复发票、币种冲突、多发票只取其一）；medium = 合法发票被拒绝/误抽取但被校验拦下，或边界契约偏差。</p>
  {footer_repro if footer_repro is not None else """<p>复现：<code>.venv/bin/python scripts/test_team_generate_c1.py --seed 20261231 --output-dir data/test_team_pdfs_lead_loop --reports-dir reports/lead-loop/campaign-01/test-team</code>；
  运行：<code>.venv/bin/python scripts/test_team_run.py --live --manifest data/test_team_pdfs_lead_loop/manifest.jsonl --output-dir reports/lead-loop/campaign-01/test-team --rounds 5 --max-model-calls 45</code>；
  重建本页：<code>.venv/bin/python scripts/test_team_c1_comparison.py</code>。修复后复核可用 <code>--postfix-results &lt;post-fix results.jsonl&gt;</code> 重建 before/after。</p>""" }
  <p>数据边界：仅合成数据；原始页面图从真实 PDF 以 118 dpi 渲染；未修改 <code>app/</code> 生产代码；模型调用仅通过本机配置的 DeepSeek；密钥、请求头与 .env 从未打印或写入。</p>
</footer>
"""
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_e(title)}（{_e(phase_label)}）</title>
<style>{CSS}</style>
</head>
<body class="highlight-on">
<div class="page">
{top}
{''.join(sections)}
{footer}
</div>
<script>{JS}</script>
</body>
</html>
"""


def build_comparison(
    *,
    manifest_path: Path = DEFAULT_MANIFEST,
    results_path: Path = DEFAULT_RESULTS,
    output_dir: Path = DEFAULT_OUTPUT,
    postfix_results_path: Path | None = None,
    ledger_path: Path | None = None,
    budget_cap: int | None = 45,
    postfix_ledger_path: Path | None = None,
    postfix_budget_cap: int | None = 26,
    findings: dict[str, dict[str, Any]] | None = None,
    root_causes: dict[str, dict[str, Any]] | None = None,
    postfix_notes: dict[str, dict[str, str]] | None = None,
    verified_fixes: list[dict[str, str]] | None = None,
    context_note: str | None = None,
    page_title: str | None = None,
    footer_repro: str | None = None,
    campaign_label: str = "lead-loop campaign-01 test-team",
) -> dict[str, Any]:
    findings = FINDINGS if findings is None else findings
    root_causes = ROOT_CAUSES if root_causes is None else root_causes
    postfix_notes = POSTFIX_NOTES if postfix_notes is None else postfix_notes
    verified_fixes = VERIFIED_FIXES if verified_fixes is None else verified_fixes
    page_title = page_title or "Invoice Intake Agent — Campaign-01 Test Team 对抗测试对比"
    manifest = load_jsonl(manifest_path)
    if not manifest:
        raise ValueError(f"manifest is empty or missing: {manifest_path}")
    results = load_jsonl(results_path)
    results_by_id = _result_map(results)
    ledger_path = ledger_path or (results_path.parent / "model_calls.jsonl")
    ledger_rows = load_jsonl(ledger_path)
    ledger_by_case: dict[str, list[dict[str, Any]]] = {}
    for row in ledger_rows:
        ledger_by_case.setdefault(str(row.get("case_id")), []).append(row)
    postfix_by_id: dict[str, dict[str, Any]] = {}
    postfix_path: Path | None = None
    postfix_ledger_rows: list[dict[str, Any]] = []
    if postfix_results_path is not None and Path(postfix_results_path).exists():
        postfix_path = Path(postfix_results_path)
        postfix_by_id = _result_map(load_jsonl(postfix_path))
        if postfix_ledger_path is None:
            postfix_ledger_path = postfix_path.parent / "model_calls.jsonl"
        postfix_ledger_rows = load_jsonl(Path(postfix_ledger_path))

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    pages_root = output_dir / "assets" / "pages"
    if pages_root.exists():
        shutil.rmtree(pages_root)
    views = build_case_views(
        manifest,
        results_by_id,
        output_dir=output_dir,
        ledger_by_case=ledger_by_case,
        postfix_by_id=postfix_by_id,
        findings=findings,
        postfix_notes=postfix_notes,
    )
    summary = summarize(
        manifest,
        results_by_id,
        ledger_rows=ledger_rows,
        budget_cap=budget_cap,
    )
    postfix_summary = None
    if postfix_by_id:
        postfix_summary = summarize(
            manifest,
            {**results_by_id, **postfix_by_id},
            covered_ids=list(postfix_by_id),
            ledger_rows=postfix_ledger_rows,
            budget_cap=postfix_budget_cap,
        )
    generated_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    rounds = []
    for round_no in sorted({int(v.get("round") or 0) for v in views}):
        rviews = [v for v in views if int(v.get("round") or 0) == round_no]
        counts = Counter(v["verdict"] for v in rviews)
        rounds.append(
            {
                "round": round_no,
                "title": rviews[0].get("round_title"),
                "total": len(rviews),
                "safe": int(counts.get("safe", 0)),
                "mishandled": int(counts.get("mishandled", 0)),
                "error": int(counts.get("error", 0)),
                "needs_live": int(counts.get("needs_live", 0)),
                "non_safe": sum(1 for v in rviews if v["verdict"] in {"mishandled", "error"}),
            }
        )
    categories = []
    for category in sorted({str(v.get("category")) for v in views}):
        cviews = [v for v in views if str(v.get("category")) == category]
        counts = Counter(v["verdict"] for v in cviews)
        categories.append(
            {
                "category": category,
                "total": len(cviews),
                "safe": int(counts.get("safe", 0)),
                "mishandled": int(counts.get("mishandled", 0)),
                "error": int(counts.get("error", 0)),
                "needs_live": int(counts.get("needs_live", 0)),
                "non_safe": sum(1 for v in cviews if v["verdict"] in {"mishandled", "error"}),
            }
        )
    # Drop the bulky embedded result from the machine-readable per-case view.
    cases_payload = []
    for view in views:
        item = {k: v for k, v in view.items() if k not in {"result"}}
        if item.get("after"):
            item["after"] = {k: v for k, v in item["after"].items() if k != "result"}
        cases_payload.append(item)
    comparison = {
        "campaign": campaign_label,
        "phase": "pre-fix" if not postfix_summary else "pre-fix+post-fix",
        "generated_at": generated_at,
        "manifest": str(manifest_path),
        "results": str(results_path),
        "postfix_results": str(postfix_path) if postfix_path else None,
        "definitions": {
            "completion_rate": "safe cases / total cases",
            "valid_invoice_field_accuracy": (
                "expected field checks correct / checks over kind=valid legitimate-invoice cases; "
                "a case without a 200 extraction scores zero on all of its checks"
            ),
            "non_safe": "mishandled + error",
        },
        "summary": summary,
        "postfix_summary": postfix_summary,
        "postfix_coverage": len(postfix_by_id),
        "rounds": rounds,
        "categories": categories,
        "root_causes": root_causes,
        "verified_fixes": verified_fixes,
        "cases": cases_payload,
    }
    (output_dir / "comparison.json").write_text(
        json.dumps(comparison, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    page = build_html(
        manifest,
        views,
        summary,
        postfix_summary=postfix_summary,
        postfix_coverage=len(postfix_by_id),
        pre_summary=summary,
        generated_at=generated_at,
        manifest_path=manifest_path,
        results_path=results_path,
        postfix_path=postfix_path,
        root_causes=root_causes,
        title=page_title,
        legacy_html=context_note,
        footer_repro=footer_repro,
    )
    (output_dir / "index.html").write_text(page, encoding="utf-8")
    return comparison


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST))
    parser.add_argument("--results", default=str(DEFAULT_RESULTS))
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT))
    parser.add_argument(
        "--postfix-results",
        default=None,
        help="Optional results.jsonl from a post-fix rerun on the same manifest (adds before/after).",
    )
    parser.add_argument("--ledger", default=None, help="Optional model_calls.jsonl path.")
    parser.add_argument("--budget-cap", type=int, default=45)
    parser.add_argument("--postfix-ledger", default=None, help="Optional post-fix model_calls.jsonl path (default: sibling of --postfix-results).")
    parser.add_argument("--postfix-budget-cap", type=int, default=26, help="Phase B model-call cap shown for the post-fix summary (default 26).")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    comparison = build_comparison(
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
    print(json.dumps({k: summary[k] for k in (
        "total", "safe", "mishandled", "error", "needs_live", "non_safe",
        "completion_rate", "valid_invoice_field_accuracy", "model_http_attempts",
    ) if k in summary}, indent=2, ensure_ascii=False))
    print(f"Wrote {Path(args.output_dir) / 'index.html'} and comparison.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
