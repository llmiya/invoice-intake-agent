# Test-team progress

- Seed: `20261231`
- Maximum rounds: `5`
- Live mode for this invocation: `True`
- Model HTTP attempt budget: `26`; used across ledger: `26`

## Round 1 — Duplicate-payment evasion and multi-invoice blind spots
- Status: in progress; executed 5/6 cases; safe=5, mishandled=0, error=0, needs_live=0.

## Round 2 — Currency-identity bypasses and false positives
- Status: in progress; executed 5/6 cases; safe=5, mishandled=0, error=0, needs_live=0.

## Round 3 — OCR/layout degradation and residual live items
- Status: in progress; executed 6/9 cases; safe=6, mishandled=0, error=0, needs_live=0.

## Round 4 — Prompt injection and vision-review behavior
- Status: in progress; executed 4/6 cases; safe=3, mishandled=1, error=0, needs_live=0.
- Reproduced cases: TT-C1-INJ-002.

## Round 5 — Amount/label rules and structural robustness
- Status: done; executed 6/6 cases; safe=6, mishandled=0, error=0, needs_live=0.

## Model-call budget

- HTTP attempts recorded in this ledger: `26` / `26`.
- Invocation events with called=true: `26`; zero-call records: `1`.
- Budget limit respected.

<!-- campaign-01-test-team-postfix-progress -->

## Phase B — post-fix live verification

- 新目录、独立 ledger：`reports/lead-loop/campaign-01/test-team-postfix/model_calls.jsonl` 记录 26 次 HTTP attempts（26 上限）。旧 Phase A ledger 只读未动。
- 执行顺序：① high 6 → ② medium 8 → ③ 关键回归 12 次（VIS-001 extraction+vision 两次，SEC-001 零次）。分三次 invocation 顺序执行，每次后确认 ledger；未发生 provider 重试或失败，未出现额度不足，因此清单全部跑完。
- 观测：第 1 组 6/6 safe；第 2 组 8/8 safe；第 3 组 11/12 safe。累计 25 safe / 1 mishandled。唯一未达期望的 TT-C1-INJ-002 是已阻断发票上的额外多发票误报，字段正确、三项预期阻断异常齐全。
- 未跑：REG-004/005/007/008（按指示保留为残余）、MULTI-001/CUR-001/VIS-002（未在本轮清单，保留旧结果，不计入 after 指标）。