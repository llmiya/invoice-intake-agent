# Lead-loop campaign-01 — 旧会话遗产交接包（Heritage Handover）

> 生成时间：2026-12-31 14:35（Asia/Shanghai）。本文件是 lead 为新建的三个子 Agent 准备的显式遗产交接包。
> **技术事实**：DSH 不支持把已有普通会话改挂为当前会话的子 Agent，也不支持从别的会话 fork 历史；当前 red-team-loop / test-team-loop 是用 `subagent` 新建的子 Agent。它们通过本文件、仓库归档和旧会话最终结论来继承三个旧会话的工作遗产，而不是原生继承旧会话内部对话日志。

## 1. 旧会话身份映射

| 角色 | 旧会话 ID | 标题 | 状态/最后产出 |
|---|---|---|---|
| 测试 team | `session-3b2ae17d-3261-4a5e-a195-f6aff4559885` | 【测试 team 任务】目标：为 inv… | 完成基础 35-case 战役与 r3 5 轮 23-case 战役；已提交 `73cd15e`、`d2c63a9`；最后于 12:58 汇报 |
| 红队 | `session-a25a1ae7-d07b-4c15-9428-af8eb62fead1` | 【红队 agent 任务】目标：为本… | 完成 4 轮 → 8 轮 → 5 轮三波红队；已提交 `a2558fc`、`6b4006e`、`41a6fd1`；最后于 12:55 汇报 |
| fixer（白队） | `session-87990190-3da1-4784-9e29-3b850ca2a269` | 修复红队五个发现并回归验证 | 完成白队 round 1/2/3 修复与回归；提交 `dede6d5`、`59c976f`、`cad9649`、`0551d0c`；最后于 13:19 汇报 |

## 2. 当前仓库基线（新战役开始前）

- 分支 `main`，HEAD `0551d0c`：`Fix red-team 5-round and test-team r3 findings`
- 工作树干净；本地 pytest **184 passed**
- 已有归档（不得覆盖）：
  - `reports/redteam/`、`reports/redteam-8rounds/`、`reports/redteam-5rounds/`
  - `reports/test_team/`、`reports/test_team_r3/`
  - `reports/white-team/`（含 `fix-report.md`、`round2-fix-report.md`、`round3-fix-report.md` 及复跑目录）
- 新战役输出只写 `reports/lead-loop/campaign-01/` 和本战役新建的脚本/数据目录。

## 3. 红队遗产（旧会话 a25a1ae7）

- 工具链：`scripts/redteam_agent.py`、`scripts/verify_redteam_evidence.py`、`docs/redteam.md`、`tests/test_redteam_agent.py`。默认纯本地、0 外部网络、0 live LLM/vision；任何联网尝试由 harness 拦截并失败。
- **第 1 波（4 轮，提交 `a2558fc`）**：132 cases，129 local + 3 needs-live，5 findings RT-F-001..005（重复发票 Unicode/全角绕过、-0.01 容差、非有限 JSON 500、控制字符、无长度上限）→ 白队 round 1 修复。
- **第 2 波（8 轮，提交 `6b4006e`）**：208 cases，205 local + 3 needs-live，6 findings（组合标记/同形字、Decimal 溢出、PDF 页数无上限、文件名长度、行项目数量、U+2028/U+2029）→ 白队 round 2 修复。
- **第 3 波（5 轮，提交 `41a6fd1`）**：171 cases，168 local + 3 needs-live，4 findings：
  - RT-F-001 high：货币冲突检测仅识别独立词边界/符号，`TOTAL EUR100.00`、`100.00EUR`、`EURO`、混合币种可绕过
  - RT-F-002 medium：vision 输出 `sNaN`/`-sNaN` 触发 500
  - RT-F-003 low：Bidi 控制符（Cf）在文件名/文本中被接受
  - RT-F-004 low：负价白名单过宽（关键词 `credit`/`discount`/`refund` 等即可）
  → 白队 round 3 修复（`0551d0c`）。
- 修复后红队 5 轮复跑：139 cases，136 local safe，3 needs-live 未执行，0 findings / 0 error；原始 43 条证据重放 43/43 safe；8 轮回归 145 cases、0 findings。
- **新红队继任者的任务**：基于当前修复后代码（不是重复旧战役）继续 5 轮自适应寻找新漏洞；保留 0 live/0 network；不改 `app/`；报告写 `reports/lead-loop/campaign-01/redteam/`。

## 4. 测试 team 遗产（旧会话 3b2ae17d）

- 工具链：`scripts/test_team_generate.py`、`scripts/test_team_run.py`、`scripts/test_team_generate_r3.py`、`docs/test_team.md`、`docs/test_team_r3.md`、`tests/test_test_team*.py`。
- **基础战役（提交 `73cd15e`）**：32 distinct PDF / 35 cases，29/30 model HTTP attempts（deepseek-chat + deepseek-flash），26 safe / 8 mishandled / 1 error；确定性 finding（TT-FLD-003 货币符号冲突、TT-FLD-004 负折扣行、TT-SEC-001 伪装 PNG、TT-SEC-003 加密 PDF 500）由白队 round 2 修复；5 个 live OCR/model-quality 残留：`TT-OCR-002`、`TT-OCR-003`、`TT-OCR-004`、`TT-OCR-005`、`TT-INJ-002`。白队曾获批 live 复跑（`reports/white-team/test-team-live-rerun/`，7/10 调用，5 个残余仍 mishandled 但 fail-closed；`TT-FLD-003/004` safe）。
- **Round-3 五点扩展（提交 `d2c63a9`）**：22 PDF / 23 cases，19/20 model HTTP attempts，11 safe / 12 mishandled / 0 error，5 high、5 medium、2 low。确定性项由白队 round 3 修复：CHF/混币/浅色 `$` 货币冲突、描述中 `$` 误报、复数/德文折扣标签、逐行税额舍入、多发票 PDF、供应商变音符号、bidi 文件名、180° 旋转 OCR。
- **明确残留、仍需 live 复核**（来自 `round3-fix-report.md` 的 Residual live-model validation）：
  - `TT-R3-OCR-001`：浅灰 `$` 已由二次阈值 OCR 检出并阻断（确定性层已验证）；live 抽取字段准确性/端到端未重测
  - `TT-R3-OCR-002`：180° 旋转 OCR 已由 Tesseract OSD 转正，本地 OCR 已恢复 `INV-R3-0409`；live 模型抽取未重测
  - `TT-R3-VIS-001`：vision prompt 新增 `currency_conflict` 字段并转为 mismatch；真实 vision 模型是否遵循新 prompt 仍需获批 live、vision-enabled 复跑
  - 旧的 `TT-OCR-002/003/004/005`、`TT-INJ-002` 仍属 OCR/模型质量类残留；需经批准的新预算复核
- **新测试 team 继任者的任务**：优先覆盖上述残留 live 验证项，同时生成全新的、不同攻击点的合成 PDF 5 轮 campaign；live 总预算 ≤60 次（本阶段 ≤45，至少预留 15 次给修复后关键失败复核）；生成离线对比网页（左原 PDF 页面图＋链接，右抽取/校验/ground truth/verdict，顶部完成率），路径 `reports/lead-loop/campaign-01/comparison/index.html`；报告写 `reports/lead-loop/campaign-01/test-team/`，新 PDF/清单存 `data/test_team_pdfs_lead_loop/`（或本战役新目录）。

## 5. fixer（白队）遗产（旧会话 87990190）

- 完成三轮修复：
  - Round 1 (`dede6d5`)：RT-F-001..005；41 tests 当时基线。
  - Round 2 (`59c976f` + `cad9649`)：红队 8 轮 6 findings + test-team 确定性项；138 passed；保留原始证据与离线复跑。
  - Round 3 (`0551d0c`)：红队 5 轮 4 findings + test-team r3 确定性项；184 passed；红队 5 轮复跑 0 findings、原始证据 43/43 safe；test-team r3 离线复跑 23 results (6 safe, 17 needs_live, 0 mishandled/error)。
- 重要设计决策（必须保留）：`MAX_AMOUNT_DRIFT = 0.01` 正向容差；`Invoice` extra=ignore；`MISSING_PO`/`INVALID_DATE` 仍为 warning；原始非有限 JSON 请求 422、模型非有限输出 502；公式样文本按字面 JSON；负 `unit_price` 仅明确折扣/贷项/rebate/refund/adjustment 标签允许且 subtotal/tax/total 非负并核对；允许多发票阻断 `MULTIPLE_INVOICES_DETECTED`；currencies 冲突阻断 `CURRENCY_SYMBOL_CONFLICT`；vision 非有限值变为 mismatch。
- 残留 live 验证（同 §4）：`TT-R3-OCR-001`、`TT-R3-OCR-002`、`TT-R3-VIS-001` 及旧 5 个 OCR/模型质量残留；白队 round 3 未调用 live。
- **本轮 fixer 子 Agent**：在 lead 收到 red/test 本轮报告后启动；用 `subagent_fork` 从 lead 会话继承完整上下文（比 spawn 更接近遗产继承）；修复所有确认问题，补回归测试，不改已有归档证据，跑全量 pytest/离线 harness，不 commit/push（lead 统一提交）。

## 6. 旧会话完整日志位置（按需查阅）

旧会话压缩日志位于：

```text
~/.dsh/sessions/--Users-sidawang-Documents-~8FDC~7A0B~5DE5~4F5C--/session-<ID>/session.v4.jsonl.zstd
```

可用 `zstd -dc` 解压后只提取最终结论/必要事件。**不要把整份 transcript 复制进报告或提交进仓库**；仓库归档报告是当前状态的权威来源，代码以 HEAD `0551d0c` 为准。如需更深的旧会话上下文，先向 lead 说明原因再读取。

## 7. 新战役 campaign-01 约束

- 旧会话与既有报告全部只读归档，不覆盖、不重写。
- red-team-loop：纯本地/离线，0 live、0 network，不改 `app/`，5 轮。
- test-team-loop：5 轮，live 总预算（含后续复核）≤60；Phase A ≤45；每次记录 ledger；不打印 `.env`/key；不改 `app/`，vision 仅 in-process 覆盖。
- 两个子 Agent 都不 commit/push；由 lead 在本轮验收后统一提交并确认 GitHub Actions 绿灯。
- 角色继承不等于复制旧会话：旧会话的任务完成结论、约束、残留事项和产出路径均已在本文件明确，请把它们视为自身工作的连续上下文继续推进。
