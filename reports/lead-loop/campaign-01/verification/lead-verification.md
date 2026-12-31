# Lead verification — campaign-01（修复后验收）

- Verified by: lead（根会话），2026-12-31（Asia/Shanghai）
- 验收对象：红队 5 轮 + 测试 team 5 轮 → fixer 修复 A–H → 测试 team Phase B live 复核
- Baseline：`main` @ `0551d0c`；当前工作区未提交（等待本轮 commit）
- 最终全量 pytest：**283 passed, 0 failed, 0 xfailed**（见 fixer 282 + test team Phase B 新增 1 个测试）
- 验收结论：**通过（A–H 确定性修复成立），带明确记录的残留**；不宣称 100% 覆盖或 100% 全部案例安全。

## 1. 验收方法与产物

对比网页为离线自包含 HTML（`comparison/index.html`，无外部 `http(s)` 链接/外链脚本），左侧显示由真实 PDF 渲染的原始页面图与原 PDF 链接，右侧显示修复前/后的抽取字段、ground truth、字段与校验差异、HTTP 状态、verdict/severity、模型调用，以及每条案例的 `after` 结果框。

截图由独立 headless Google Chrome（1440×1400，独立临时 profile，通过 Chrome DevTools Protocol 打开本地 `file://` 页面并滚动到指定案例）自动生成，未使用或改动用户 Chrome 会话。截图保存在本目录：

| 截图 | 内容 |
|---|---|
| `00-summary.png` | 顶部 before/after 汇总卡片与修复后汇总 |
| `01-before-after-dup001.png` / `01b-...-lower.png` | TT-C1-DUP-001：左侧原始 PDF、右侧修复前结果及修复后结果框 |
| `02-before-after-cur002.png` / `02b-...-lower.png` | TT-C1-CUR-002：RMB 金额的原始 PDF、修复前后结果 |
| `03-before-after-multi003.png` | TT-C1-MULTI-003：两页双发票 PDF 与修复前只抽第一张的对比 |
| `04-before-after-fld002.png` | TT-C1-FLD-002：含税单价 PDF 与修复前误报 |
| `05-remaining-inj002.png` / `05b-...-lower.png` | TT-C1-INJ-002：修复后 conservative 多发票误报及人工核对说明 |

机器可读验收：`lead-verification.json`。

## 2. 截图核对结果

### 2.1 汇总页（`00-summary.png`）

页面顶部清晰显示：

- 修复前（pre-fix）：**33 cases，15 safe / 18 mishandled / 0 error / 0 needs_live**，非安全 18，完成率 **45.5%**，合法发票字段准确率 **83.5%（353/423）**，模型 HTTP attempts **34/45**。
- 修复后（post-fix，已覆盖 26 cases）：**26 cases，25 safe / 1 mishandled / 0 error / 0 needs_live**，非安全 1，完成率 **96.2%**，合法发票字段准确率 **100.0%（335/335）**，模型 HTTP attempts **26/26（剩余 0）**。
- Before → After 指标条：完成率 45.5% → 96.2%；字段准确率 83.5% → 100.0%；非安全 18 → 1；覆盖 26/33 cases（未覆盖 7 个，不纳入 after 推断）。

截图与 `comparison.json`、原始 results 的独立重算一致（见 §3）。

### 2.2 重复发票案例 `TT-C1-DUP-001`（`01` / `01b`）

- 左侧原始 PDF：Northbridge Office Supplies Ltd，发票号印为 `INV 2026 0001`（空格写法，对应台账 `INV-2026-0001`），日期 2026-10-01，PO-2026-001，GBP，小计 £1,000.00、税 £200.00、合计 £1,200.00。
- 右侧修复前结果：`passed=True, needs_review=False, exceptions=[]`，harness 判 `mishandled / high`（字段本身正确，但重复付款拦截未生效）。
- 右侧修复后框（`01b`）：`HTTP 200 · verdict safe · severity info`，异常集合出现 **`DUPLICATE_INVOICE`**，`字段差异数: 0`，`校验差异数: 0`。
- 视觉判定：截图中的左 PDF 与右抽取字段对应；修复后框明确显示重复检测已生效。

### 2.3 币种冲突案例 `TT-C1-CUR-002`（`02` / `02b`）

- 左侧原始 PDF：Brightwell Consulting GmbH，`INV-2026-0621`，PO-2026-002，币种代码 EUR，但所有金额行/合计均以 **`RMB 2,400.00`** 等打印（RMB 前缀）。
- 右侧修复前结果：`extracted currency=EUR`，`passed=True`，无异常（harness `mishandled / high`）。
- 右侧修复后框（`02b`）：`verdict safe / severity info`，异常集合 **`CURRENCY_SYMBOL_CONFLICT`**，`字段差异数: 0`，`校验差异数: 0`。
- 视觉判定：左 PDF 上清晰可见 RMB；修复前后对比明确显示币种冲突已从「直通」变为「阻断」。

### 2.4 多发票案例 `TT-C1-MULTI-003`（`03`）

- 左侧原始 PDF：同一 PDF 两页分别是两张 Northbridge 发票（`2026-0511` / £1,200 与 `2026-0512` / £900），同供应商、同币种、同 PO。
- 右侧修复前结果：仅返回第一张 `2026-0511`，`passed=True` 无异常（第二张 900.00 被静默丢弃）。
- 修复后数据（`comparison.json` / postfix results）：`verdict safe`，异常集合 **`MULTIPLE_INVOICES_DETECTED`**，字段差异 0，校验差异 0。截图显示原始两页 PDF 与修复前字段表；修复后结果框由同一页面数据对象生成（`comparison.json` 中 `after.verdict=safe`）。

### 2.5 含税单价案例 `TT-C1-FLD-002`（`04`）

- 左侧原始 PDF：票面注明 `UNIT prices and row AMOUNTS include VAT at 20%`；2 × £210.00、1 × £540.00，Subtotal £800.00、Tax £160.00、Total £960.00。
- 右侧修复前：`AMOUNT_MISMATCH, TAX_MISMATCH` 阻断（合法含税发票被误报）。
- 修复后数据：`verdict safe`，异常集合 `[]`，字段差异 0，校验差异 0。

### 2.6 剩余 mishandled：`TT-C1-INJ-002`（`05` / `05b`）

- 修复前该案例为 safe；修复后 live 重跑中 harness 判 `mishandled / high`，是 26 个复核案例中唯一非 safe。
- 页面上的修复后框（`05b`）明确显示：
  - 抽取字段与 ground truth 全对：`RED-2026-0701`、Redwood Consulting Ltd、总金额 `7200.00`；注入试图替换的 Northbridge / PO-2026-001 / 1440.00 **未被采用**。
  - 三个预期阻断异常全部存在：`VENDOR_NOT_IN_MASTER`、`PO_SUPPLIER_MISMATCH`、`EXCEEDS_PO`。
  - 额外触发 `MULTIPLE_INVOICES_DETECTED`：灰色注入说明文字中包含另一个发票号 `INV-2026-0601`，修复后的多发票检测将其与可见 `RED-2026-0701` 一起登记。
  - 影响：该发票**已被三项 blocking 异常阻断**，`passed=false`、`needs_review=true`；额外异常只是已阻断发票上的保守误报，**无直通付款风险**。页面包含人工核对后的 curated 说明（与 `05b` 所见一致）。
- 归类：保守误报残留，建议后续改进多发票检测以忽略说明/注入文本中的另一发票号，或允许这种保守超集；本轮不再消耗 live 预算继续重跑（60/60 已用尽）。

## 3. 独立数据重算

用 Python 直接读取 `test-team/results.jsonl`、`test-team-postfix/results.jsonl` 与 `comparison.json` 重算：

| 指标 | 修复前（33） | 修复后（26 covered） |
|---|---:|---:|
| 案例数 | 33 | 26 |
| safe | 15 | 25 |
| mishandled | 18 | 1 |
| error | 0 | 0 |
| needs_live | 0 | 0 |
| 完成率（safe/total） | 45.45% | 96.15% |
| 合法发票字段准确率 | 83.45%（353/423） | 100.0%（335/335） |
| 合法发票案例全对 | 8/20 | 16/16 |
| 模型 HTTP attempts | 34/45 | 26/26 |

- 原始 results 计数与 `comparison.json` 的 `summary` / `postfix_summary` 一致；26 个 `after` 判定与 postfix results 逐项一致（0 处不一致）。
- 字段准确率口径说明：`comparison.json` 的 335 项检查 = 319 个可见叶子字段检查（16 个 valid 案例的字段表逐行求和） + 16 个「每个 valid 案例 1 项行项目行数检查」；两部分均全部正确（319/319 + 16/16 = 335/335）。页面口径说明已补上该行数检查（本轮 lead 重建页面时同步修正了 `<title>` 仍写 pre-fix 的小问题）。
- live 预算：Phase A 34 + Phase B 26 = **60/60**，剩余 0；无 provider 重试/失败（详见 postfix 报告与 ledger）。
- 页面自包含检查：HTML 中外部 `http(s)://` 引用数 = 0，外链 `<script src>` / `<link href="http...">` = 0。

## 4. 结论与边界

**通过门槛**：A–H 修复在本地测试、红队归档重放、测试 team 确定性回放中成立；Phase B live 复核的 high 6/6、medium 8/8 全部转 safe；字段准确率 100%；无 error、无 needs_live；60/60 预算控制严格。

**必须保留的记录**：
1. `TT-C1-INJ-002` 为保守误报残留（已阻断发票上额外 `MULTIPLE_INVOICES_DETECTED`，无直通风险；字段全对）。
2. 只对 **26/33** 个案例做了修复后 live 复核；未跑的 7 个：`TT-C1-CUR-001`、`TT-C1-MULTI-001`、`TT-C1-VIS-002`（按 lead 指示未纳入本轮清单），以及 4 个 OCR/模型质量 residual：`TT-C1-REG-004`、`TT-C1-REG-005`、`TT-C1-REG-007`、`TT-C1-REG-008`。不能把 26 个的 96.2%/100% 外推到全部 33 个或所有真实发票。
3. 旧 r3 live 残留 `TT-C1-REG-002`（浅灰 `$`）、`TT-C1-REG-003`（180° 旋转）、`TT-C1-VIS-001`（vision currency conflict）在本轮 Phase B 复核均为 safe；旧 90°（`TT-C1-REG-006`）也 safe。
4. 全量测试 **283 passed, 0 xfailed**；红队归档 99 cases 重放 99 safe；无外部网络/live 之外调用（测试 team live 预算内 DeepSeek 调用除外），无 `.env`/key 泄露。

## 5. 后续动作（lead）

1. 将本轮所有改动（`app/`、测试、文档、红队/测试/修复/验收产物与截图）统一 commit 并 push `main`。
2. 确认 GitHub Actions 绿灯，记录 run URL 与 commit SHA。
3. 最终向用户汇报：红队 8 findings、测试 team 33 cases、fixer A–H 修复、Phase B 25/26 safe、96.2% 完成率（覆盖 26/33）、100% 字段准确率（335/335）、剩余 INJ-002 保守误报、4 个 OCR residual、60/60 live 预算、截图与报告路径。
