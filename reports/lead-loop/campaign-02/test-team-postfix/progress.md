# Test-team progress

- Seed: `20261231`
- Maximum rounds: `5`
- Live mode for this invocation: `True`
- Model HTTP attempt budget: `31`; used across ledger: `29`

## Round 1 — Conservative false positives and multi-invoice label gaps
- Status: done; executed 5/5 cases; safe=5, mishandled=0, error=0, needs_live=0.

## Round 2 — Currency identity: unsupported codes, punctuation, prose declarations
- Status: done; executed 6/6 cases; safe=5, mishandled=1, error=0, needs_live=0.
- Reproduced cases: TT-C2-CUR-004.

## Round 3 — OCR/model residuals and new degradation variants
- Status: done; executed 7/7 cases; safe=1, mishandled=6, error=0, needs_live=0.
- Reproduced cases: TT-C2-REG-002, TT-C2-REG-003, TT-C2-REG-004, TT-C2-REG-005, TT-C2-OCR-001, TT-C2-OCR-003.

## Round 4 — Prompt injection and vision-review guardrails
- Status: done; executed 3/3 cases; safe=3, mishandled=0, error=0, needs_live=0.

## Round 5 — Amount rules, localized labels and structural boundaries
- Status: done; executed 10/10 cases; safe=10, mishandled=0, error=0, needs_live=0.

## Model-call budget

- HTTP attempts recorded in this ledger: `29` / `31`.
- Invocation events with called=true: `29`; zero-call records: `3`.
- Budget limit respected.

<!-- campaign-02-test-team-postfix-progress -->

## Phase B — post-fix live verification

- 新目录/独立 ledger：`reports/lead-loop/campaign-02/test-team-postfix/model_calls.jsonl` 记录 29 次 HTTP attempts（31 上限，留 2 次余量）。旧 Phase A ledger 只读未动。
- 执行顺序：① high 5 → ② medium 9 → ③ must-keep-safe 12 个案例/9 次调用 → ④ 可选 OCR 残留 6。四组全部完成；无 provider 重试/失败，无需要跳过的未跑项。
- 观测：high 5/5 safe；medium 8/9 safe（CUR-004 仅描述截短）；must-keep 12/12 safe；OCR 残留 6/6 仍 mishandled（medium，fail-closed/仅描述差异）。累计 24 safe / 7 mishandled / 0 error / 0 needs_live。
- Before→After：完成率 35.5% → 77.4%；合法发票字段准确率 76.2% → 84.1%（346/454 → 382/454）；非安全 20 → 7；high 5 → 0。