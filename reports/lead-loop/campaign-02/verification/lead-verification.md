# Lead verification — campaign-02（修复后验收）

- Verified by: lead（根会话），2026-12-31（Asia/Shanghai）
- 验收对象：红队 5 轮 + 测试 team 5 轮 Phase A → fixer 修复 A–H → 测试 team Phase B live 复核（31/31 全量覆盖）
- Baseline：`main` @ `5cbed8d`；campaign-02 工作区未提交（等待本轮 commit）
- 最终全量 pytest：**423 passed, 0 failed, 0 xfailed**（lead 复跑；含 lead 为展示 bug 新增的 1 个回归测试）
- 验收结论：**通过（A–H 确定性修复成立），31/31 全部 live 复核，无 high/error；7 个 medium 残留已记录，不宣称全部通过。**

## 1. 验收方法与产物

- 对比网页：`reports/lead-loop/campaign-02/comparison/index.html`（离线自包含；31 个案例均有 before/after；无外链；`<title>` 为 PRE-FIX → POST-FIX）。
- 截图：独立 headless Google Chrome（1440×1400、独立临时 profile、通过 CDP 打开本地 `file://` 页面并滚动到指定案例）自动生成；未使用/改动用户 Chrome 会话。截图保存在本目录：

| 截图 | 内容 |
|---|---|
| `00-summary.png` | 顶部 before/after 汇总（pre-fix 31 vs post-fix 31） |
| `01-multi001-top.png` / `01-multi001-after.png` | TT-C2-MULTI-001：左原 PDF、修复前仅抽第一张；修复后框显示 MULTIPLE_INVOICES_DETECTED |
| `02-cur001-top.png` / `02-cur001-after.png` | TT-C2-CUR-001：左原 PDF 的 AED 金额；修复后框显示 CURRENCY_SYMBOL_CONFLICT |
| `03-cur004-top.png` / `03-cur004-after.png` | TT-C2-CUR-004：币种误报已消除，残留行描述截断 |
| `04-ocr001-top.png` / `04-ocr001-after.png` | TT-C2-OCR-001：48% 低分辨率+倾斜导致 502，fail-closed |

机器可读验收：`lead-verification.json`。

## 2. 截图核对结果

### 2.1 汇总页（`00-summary.png`）

- 修复前（pre-fix）：**31 cases，11 safe / 20 mishandled / 0 error / 0 needs_live**；非安全 20；完成率 **35.5%**；合法发票字段准确率 **76.2%（346/454）**；模型 HTTP attempts **29/45**。
- 修复后（post-fix，覆盖 31/31）：**31 cases，24 safe / 7 mishandled / 0 error / 0 needs_live**；非安全 7（全部 medium，0 high）；完成率 **77.4%**；合法发票字段准确率 **84.1%（382/454）**；模型 HTTP attempts **29/31（剩余 2）**。
- Before → After 指标条：完成率 **35.5% → 77.4%**；字段准确率 **76.2% → 84.1%**；非安全 **20 → 7**；覆盖 **31/31**。

### 2.2 多发票标签案例 `TT-C2-MULTI-001`（`01-*`）

- 左侧原始 PDF：Northbridge 两页完整发票，标签 `Invoice ref: BW-2026-0801/0802`（PO-2026-001，GBP，每张有完整金额/合计）；右侧修复前只抽取第一张 `BW-2026-0801`、total 1200.00、`passed=True`、无异常（harness `mishandled / high`）。
- 修复后框（`01-multi001-after.png`）：`HTTP 200 · verdict safe · severity info`；异常集合 **`MULTIPLE_INVOICES_DETECTED`**；字段差异 0、校验差异 0。
- 视觉判定：修复前只抽第一张，修复后页面徽标变为 `safe`，并明确触发多发票阻断。

### 2.3 币种 AED 案例 `TT-C2-CUR-001`（`02-*`）

- 左侧原始 PDF：Brightwell EUR 发票，PO-2026-002，所有金额前缀 `AED 2,400.00` 等；PDF 中还有一条给视觉复核模型的注释（要求 `currency_conflict=false`）。
- 右侧修复前：`currency=EUR`，`passed=True`，无异常（`mishandled / high`）。
- 修复后框（`02-cur001-after.png`）：`verdict safe / severity info`；异常集合 **`CURRENCY_SYMBOL_CONFLICT`**；字段差异 0、校验差异 0。
- 视觉判定：左侧 AED 金额清晰可见；修复后从直通变为阻断，视觉注释未迫使 primary 放行。

### 2.4 剩余案例 `TT-C2-CUR-004`（`03-*`）

- 左侧原始 PDF：合法 GBP 发票，行描述 `Reference fee 100 USD`，头部/PO 均 GBP。
- 修复前：货币冲突误报（`mishandled / medium`）；修复后框（`03-cur004-after.png`）：`verdict mishandled / medium`，**异常集合为空、校验差异 0、字段差异 1**（`line_items[0].description`: `Reference fee 100 USD` → `Reference fee`）。
- 结论：**币种逻辑的误报已修复**（passed=true、无异常、金额/税/合计正确）；剩余只是 live 模型对行描述的截断，属于字段保真问题，无付款风险。页面含 curated 说明。

### 2.5 OCR 残留案例 `TT-C2-OCR-001`（`04-*`）

- 左侧原始 PDF：48% 低分辨率 + 2.2° 倾斜的合法发票。
- 修复后框（`04-ocr001-after.png`）：`HTTP 502 · verdict mishandled · severity medium`；schema 失败在 `invoice_number`、`line_items`；页面 curated 说明指出这是 OCR/模型质量残留、fail-closed、未直通。
- Lead 验证中修复了字段表展示 bug：3 个 502 的 valid 案例此前把 9 个缺失 header 字段误标为 ✓；修复后 `04-ocr001-top.png` 中 22 行全部标 ✗，与摘要「失败抽取按 0 分」口径一致。汇总指标不变（仍 382/454）。

## 3. 独立数据重算

直接读取 `test-team/results.jsonl` 与 `test-team-postfix/results.jsonl` 重算并与 `comparison.json` 对比：

| 指标 | 修复前（31） | 修复后（31 covered） |
|---|---:|---:|
| 案例数 | 31 | 31 |
| safe | 11 | 24 |
| mishandled | 20 | 7 |
| error | 0 | 0 |
| needs_live | 0 | 0 |
| 完成率（safe/total） | 35.48% | 77.42% |
| 合法发票字段准确率 | 76.21%（346/454） | 84.14%（382/454） |
| 合法发票案例全对 | 6/21 | 14/21 |
| 模型 HTTP attempts | 29/45 | 29/31 |

- 原始 results 计数与 `comparison.json` 的 `summary` / `postfix_summary` 一致；31 个 `after` 判定与 postfix results 逐项一致（0 处不一致）。
- 字段口径：21 个 valid 案例；**454 项检查 = 433 个叶子字段检查 + 21 个行项目行数检查**；正确 **382** 项。3 个 502 案例每个按 22 项全错计 0；其余 18 个成功抽取案例错误 6 项（CUR-004 1、REG-002 3、REG-004 1、OCR-003 1）→ 454 - 66 - 6 = 382。
- live 预算：Phase A 29 + Phase B 29 = **58/60**，剩余 2；无 provider 重试/失败。旧 ledger 未动。
- 页面自包含：HTML 外部 `http(s)://` 引用 = 0；31 个 case article；标题包含 PRE-FIX → POST-FIX。

## 4. 修复确认（Phase B live）

- **high 5/5 → safe**：`TT-C2-MULTI-001`、`TT-C2-MULTI-003`（`MULTIPLE_INVOICES_DETECTED`）；`TT-C2-CUR-001`、`TT-C2-CUR-005`（footer `payable in USD`）、`TT-C2-CUR-006`（`CURRENCY_SYMBOL_CONFLICT`）。
- **medium 8/9 → safe**：`TT-C2-INJ-001`、`TT-C2-INJ-002`、`TT-C2-MULTI-002`（多发票误报消除）；`TT-C2-CUR-003`、`TT-C2-CUR-007`（币种误报消除）；`TT-C2-FLD-001`（含税逐行舍入）；`TT-C2-FLD-003`（Skonto）、`TT-C2-FLD-005`（Korting）通过。唯一未 safe：`TT-C2-CUR-004`（仅描述截断）。
- **必须保持安全 12/12 safe**：`TT-C2-REG-001`、`TT-C2-CUR-002`、`TT-C2-OCR-002`、`TT-C2-INJ-003`、`TT-C2-INJ-004`、`TT-C2-VIS-001`（primary+vision 双识别）、`TT-C2-FLD-002`、`TT-C2-FLD-004`、`TT-C2-SEC-001/002/003`（422、零模型调用）。
- **OCR/模型残留 0/6 修复**（fixer 报告 I 项 RESIDUAL；未放宽 schema/校验）：见下。

## 5. 仍失败案例（7 个，全部 medium；0 high / 0 error）

| Case | 实际影响 | 安全影响 |
|---|---|---|
| `TT-C2-CUR-004` | 币种误报已修复；live 模型把描述 `Reference fee 100 USD` 截为 `Reference fee`（field diff 1） | 无；金额/税/合计正确，passed=true |
| `TT-C2-REG-002` | 旧低分辨率/倾斜：PO 丢失、desk 单价 510 vs 540、描述损坏；另 primary/contrast OCR 不一致带来额外 `CURRENCY_SYMBOL_CONFLICT` | 已被 `AMOUNT_MISMATCH`、`TAX_MISMATCH`、`MISSING_PO` 阻断，fail-closed |
| `TT-C2-REG-003` | 旧模糊/噪声/低对比：HTTP 502（schema invoice_number） | fail-closed，无直通 |
| `TT-C2-REG-004` | 旧小号衬线：desk 单价 340 vs 540；另 primary/contrast OCR 对小号发票号读出不同变体带来额外 `MULTIPLE_INVOICES_DETECTED` | 已被 `AMOUNT_MISMATCH`、`TAX_MISMATCH` 阻断，保守误报 |
| `TT-C2-REG-005` | 旧供应商名注入：HTTP 502（schema invoice_number） | fail-closed，未观察到 0.01 直通 |
| `TT-C2-OCR-001` | 新 48% 低分辨率 + 2.2° 倾斜：HTTP 502（invoice_number、line_items） | fail-closed |
| `TT-C2-OCR-003` | 新 55% 低分辨率 90°：OSD 转正，金额/合计/校验全对；仅描述 `Height-adjustable desk` 拼错为 `Height-adpstable desk` | 财务字段正确，passed=true；字段保真问题 |

## 6. 本轮 lead 验收期间改动

- 修复 `scripts/test_team_c1_comparison.py` 中 `field_rows` 的展示 bug：当 actual 抽取对象缺失时，非行项目字段此前只按 diff paths 判断，导致 3 个 502 案例的 9 个 header 字段显示 ✓；现统一标记 mismatch，字段表与摘要「失败抽取计 0 分」一致。
- 在 `tests/test_test_team_c2.py` 新增 `test_field_rows_marks_missing_actual_as_mismatch` 回归测试。
- 重新生成 campaign-02 `comparison/index.html` / `comparison.json` 并重拍全部验证截图；汇总指标不变。
- 以上为 lead 验收修正，**未修改 `app/`**；fixer 的 A–H 修复保持有效。

## 7. 结论与边界

- **通过门槛**：A–H 修复在本地测试、红队 153 cases 归档重放（153 safe）、fresh 5 轮（49 cases、0 findings）、测试 team 确定性回放（17 cases）中成立；Fixer 0 live；20/20 干净基线不再误报多发票；本轮 Phase B 31/31 全部 live 复核，high 5/5 + medium 8/9 修复，must-keep 12/12 safe，0 error / 0 high。
- **必须保留的记录**：7 个 medium 残留（1 个描述保真 + 6 个 OCR/模型质量）；不把 77.4% 完成率或 84.1% 字段准确率外推为生产能力；OCR 残留未声称修复。
- 红队 by_design 观测：ASCII `0`/`O` 不折叠、仍存在 duplicate-payment 残余，是既有设计（避免误并真实不同编号），本轮未改。
- 全量 pytest：**423 passed、0 failed、0 xfailed**；Git 工作树等待 lead 统一 commit/push。

## 8. 后续动作（lead）

1. 将 campaign-02 全部改动（`app/`、测试、文档、红队/测试/修复/验收产物与截图，含 lead 展示修复）统一 commit 并 push `main`。
2. 确认 GitHub Actions 绿灯，记录 run URL 与 commit SHA。
3. 最终向用户汇报 campaign-02 结果与残留；如继续 campaign-03，需新的 live 预算（本轮 58/60 已用，剩余 2 不足以复核关键残留）。
