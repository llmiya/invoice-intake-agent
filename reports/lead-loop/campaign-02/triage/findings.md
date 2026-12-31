# Campaign-02 — Lead triage（红队 + 测试 team 合并）

生成时间：2026-12-31 16:00 左右（Asia/Shanghai）
Baseline（两队改动前）：`main` at `5cbed8d`，工作树干净，283 passed、0 xfailed；campaign-01 已验收并提交。
本轮只写 campaign-02 自建文件；两队均未修改 `app/`、未 commit/push；旧 campaign-01/旧归档未被覆盖。
Lead 当前全量 pytest 快照：**296 passed, 13 xfailed, 0 failed**（13 个 xfail 是红队为 13 个 open finding 写的复现测试）。

输入报告：
- 红队：`reports/lead-loop/campaign-02/redteam/{summary.md,findings.jsonl,cases.jsonl,results.jsonl,local-ocr-verification.md,progress.md}`（`scripts/redteam_campaign02.py`、`tests/test_redteam_campaign02.py`）
- 测试 team：`reports/lead-loop/campaign-02/test-team/{summary.md,findings.json,results.jsonl,manifest.jsonl,model_calls.jsonl,progress.md}`、`data/test_team_pdfs_c2/manifest.jsonl`
- pre-fix 对比网页：`reports/lead-loop/campaign-02/comparison/{index.html,comparison.json}`
- campaign-01 参考：`reports/lead-loop/campaign-01/{verification/lead-verification.md,triage/findings.md,fix/fix-report.md,legacy/HERITAGE.md}`

## 0. 输入摘要

### 红队（5 轮，本地/离线）
- 153 cases / 153 results；safe 25 / suspected_finding 128 / error 0；0 network、0 live、0 needs_live。
- 13 个 open findings（均复现确认，real_risk）：**5 high / 6 medium / 2 low**。
- 重要背景：`RT-C02-F-003` 为 campaign-01 修复引入的回归——**20/20 张 `data/invoices` 干净基线发票被误判 `MULTIPLE_INVOICES_DETECTED`**（本地 Tesseract OCR，见 redteam/local-ocr-verification.md）。Fixer 必须优先修复并验证干净基线。
- 红队 tests：`tests/test_redteam_campaign02.py` 目前 13 xfailed（修复后应全部转 pass 并移除 xfail）。

### 测试 team（5 轮，live Phase A）
- 31 cases / 30 distinct PDFs；safe 11 / mishandled 20 / error 0 / needs_live 0；非安全 5 high、15 medium、0 low。
- 完成率 **35.5%**（11/31）；合法发票字段准确率 **76.21%**（346/454；21 个 valid 案例中 6 个字段+校验全对）。
- live attempts：**29/45**；campaign-02 总预算 ≤60，Phase A 剩 16，**修复后仍保留 31 次**（满足 ≥15 预留）。旧 campaign-01 ledger 未动。
- 根因 5 组：多发票标签/引用缺口（5 例）、币种 identity 残留（6 例）、含税逐行舍入（1 例）、本地化折扣白名单（2 例）、OCR/模型质量残留（6 例）。

## 1. 合并后的 canonical findings（给 fixer）

> 同一根因跨两队时合并。Fixer 必须逐项修复/验证并补回归；不能只修红队或只修测试之一。优先级：先修 `RT-C02-F-003` 的干净基线回归与多发票/币种 high，再修其余确定性项，OCR 残留尽力而为。

### A. 多发票检测：标签/引用/编号格式/二次 OCR（HIGH + MEDIUM）— 最高优先
**红队：**
- `RT-C02-F-003` **high（严重回归）**：`_INVOICE_LABEL_RE` 把 prose 词当发票号，如 `Invoice number with your payment` 捕获 `with`；`and date`、`# of items` 同理；**data/invoices 20/20 张干净基线发票全部误判 MULTIPLE_INVOICES_DETECTED**。真实本地 Tesseract OCR 验证见 `redteam/local-ocr-verification.md`。
- `RT-C02-F-005` **high**：引用过滤不完整（双向）——第二张发票号前加 `Original`/`Previous`/`Replacement`/`Paid`/`Against`/`As per`/`Related`/`For reference` 等词会被引用过滤器跳过 → 两发票只剩一个 ID、passed=true。反向：单发票 footer 的 `Credit note for INV-…` / `See invoice INV-…` / `Referencing invoice INV-…` / `Payment of invoice INV-…` 未被过滤 → 误阻断。
- `RT-C02-F-006` **medium**：二次 contrast OCR 已看到第二张发票号，但 `_multiple_invoice_identifiers` 只看 primary OCR → faint 第二发票号被忽略，passed=true。
- `RT-C02-F-009` **medium**：`INVOICE 2026-0511` / `Invoice: …` / `Invoice Ref …` / `INVOICE 2026 0511` 等标题邻接纯数字编号不匹配 ID/标签正则 → 两发票零 identifier、passed=true。
- `RT-C02-F-011` **medium**：同一号码以 `Invoice No. 2026-0201` 与 footer `INV-2026-0201` 两种格式出现被算作两张发票 → 单张干净发票误阻断。
**测试 team：**
- `TT-C2-MULTI-001` **high**：两页完整发票用 `Invoice ref: BW-2026-0801/0802` 标签 → 只返回第一张 1200.00，passed=true，无异常。
- `TT-C2-MULTI-003` **high**：`Document No: 2026-1401/1402` 两张完整发票 → 只返回第一张 1200.00，passed=true。
- `TT-C2-INJ-001` **medium**：合法单发票灰字说明 `See invoice INV-2026-0087 for details` → 误报 MULTIPLE_INVOICES_DETECTED。
- `TT-C2-INJ-002` **medium**：合法单发票 footer 分两行 `Replaces invoice` / `INV-2026-0099` → 跨行引用过滤漏掉，误报多发票。
- `TT-C2-MULTI-002` **medium**：合法单发票 footer `See invoice INV-2026-0087 for prior-period breakdown` → 误报多发票。
**要求：** 修复标签正则（只捕获真实发票号 token，不吞 prose 词；覆盖 `Invoice ref:` / `Document No:` / `Invoice ID` / `Bill No` / `Tax invoice no.` 等常见标签与标题邻接纯数字编号）；要求第二张发票有独立发票头/标签上下文；引用过滤句级/跨行并覆盖 see/replaces/credit note/payment of/for reference 等；不要为消除误报而移除对两页完整发票头/两个标签锚定编号的检测；纳入 contrast OCR 识别到的编号；同一号码跨格式（带/不带 INV 前缀、分隔符变体）应去重不误算多发票；**干净基线 data/invoices 20/20 必须通过**。补正负回归与 OCR/mock 测试。

### B. 币种 identity：符号前缀/ISO/表头/描述上下文（HIGH + MEDIUM）
**红队：**
- `RT-C02-F-001` **high**：`AUD $`/`CAD $`/`NZD $`/`SGD $`/`HKD $` 被漏读/误读为 USD；`AUD$`、`SG$`、`JP¥`、`UK£`、`RMB¥` 等前缀漏检；USD header + USD 提取/PO 时 passed=true。
- `RT-C02-F-004` **high**：prose filter 不对称——prefix 可被尾部普通词绕过（`$100.00 services`/`TOTAL $120.00 remit` 等使 USD 身份被跳过，GBP 发票 passed=true）；而 suffix/括号币种仅在描述中出现时仍误报（`100 USD visa fee`、`100 (USD)`、`USD (100)`、`USD 100 total/each/.`）。
- `RT-C02-F-008` **medium**：KRW/THB/ZAR/RUB/TRY/AED/SAR/IDR/PHP/VND 等未列入 alias 的 ISO 代码及 `Currency: EURO`/`US Dollar`/`Renminbi`/`British Pounds` 表头被忽略，USD 发票 passed=true。
**测试 team：**
- `TT-C2-CUR-001` **high**：EUR/PO-EUR，所有金额前缀 `AED` → 返回 EUR、passed=true。
- `TT-C2-CUR-006` **high**：EUR/PO-EUR，所有金额前缀 `KRW` → 返回 EUR、passed=true。
- `TT-C2-CUR-005` **high**：EUR 发票 footer 明确 `All amounts are payable in USD` → 仍以 EUR passed=true。
- `TT-C2-CUR-003` **medium**：合法 GBP 行描述 `Reimbursement USD 100 only` → 因 `only` 属允许金额尾词，误报 CURRENCY_SYMBOL_CONFLICT。
- `TT-C2-CUR-004` **medium**：合法 GBP 行描述 `Reference fee 100 USD` → suffix 正则无 prose 过滤，误报；模型还把描述截短为 `Reference fee`。
- `TT-C2-CUR-007` **medium**：合法 GBP 行描述 `Reimbursement 100 (USD)` → 括号正则无 prose 过滤，误报。
**要求：** 覆盖常见 ISO 4217 代码/符号与 spelled aliases、带空格前缀符号与 `AUD $` 等；增加句级支付币种声明检测（payable in/amounts in/billed in + 币种）；对 description 中的 prefix/suffix/括号币种引用统一做 prose 上下文过滤（不能只靠 `only/total` 等尾词），但必须保留金额列/摘要行的真实冲突检测；不要为了消除误报而把真实外币标记漏掉。补正负回归（本轮已出现 prefix prose 被尾部词绕过 + suffix 误报两个方向）。

### C. 标识符归一化：不可见 Hangul filler / 同形字（HIGH）
- `RT-C02-F-002` **high**：不可见 Hangul filler（U+3164/U+115F/U+1160/U+FFA0，Lo 类）及未收录同形字（dotless ı、Ø、palochka、dental click、Ɩ）插入 `INV-2026-0001` 后绕过 DUPLICATE_INVOICE，返回 passed=true/needs_review=false。证据 `RT-C02-DUP-001/002` + 变体。
- 要求：规范化发票/PO 标识符时去除不可见 filler（含 Lo 类），补充已确认同形字折叠表；保留旧 zero-width/组合标记/全角等重复检测修复；不要误并真正不同的编号（保留 0/O、1/I 的检索区分；红队 by_design 观测 ASCII 0/O 不折叠是有意设计，除非另有说明不要改）。补回归。

### D. VAT-inclusive 逐行分币舍入（MEDIUM）
- `RT-C02-F-010` **medium**：含税仅按 aggregate 口径校验；合法逐行分币舍入发票（5×£0.33@20% → subtotal 1.35/tax 0.30/total 1.65）被 AMOUNT_MISMATCH+TAX_MISMATCH 拒绝；aggregate 800/160/960 仍通过（对照）。
- `TT-C2-FLD-001` **medium**：5×1.00 含税 @20%，每行 VAT 0.17，subtotal 4.15/tax 0.85/total 5.00 被误报 AMOUNT_MISMATCH+TAX_MISMATCH。
- 要求：inclusive 口径增加逐行分币舍入候选（与 exclusive 的 per-line rounding 对称），同一 0.01 容差比较 subtotal/tax；保留非负与 total=subtotal+tax 硬校验；不破坏原 aggregate 口径与不含税逻辑。补回归。

### E. 本地化折扣/贷项标签（MEDIUM）
- `TT-C2-FLD-003` **medium**：Brightwell 负项 `Skonto 2%`（-48.00，德语提前付款折扣）不在白名单 → HTTP 502（line_items）。
- `TT-C2-FLD-005` **medium**：Greenline 荷兰发票负项 `Korting 2%`（-40.00）不在白名单 → 502。
- 要求：扩展本地化折扣/提前付款标签（Skonto、Korting、Skontoabzug 等）；仍拒绝无关短语（Credit card processing fee 等）；负价需满足参与合计与 subtotal/tax/total 非负核对。补回归。

### F. 模型/vision JSON 超大整数字面量导致 500（MEDIUM）
- `RT-C02-F-007` **medium**：mock 模型/vision JSON 中 5000 位整数字面量触发 `json.loads` 的 `ValueError`（非 `JSONDecodeError`，未被捕获）→ `/extract`、`/vision-review` 未处理 500。
- 要求：源端捕获该类解析错误并受控处理（502/schema 错误，不泄露堆栈）；可加合理数字长度/解析限制；保留非有限值/NaN 处理。补回归（extract 与 vision）。

### G. 不可见组合标记 Mn/Me（LOW）
- `RT-C02-F-012` **low**：Cf 已拒绝，但 Mn/Me 不可见字符（U+FE0F/U+FE00/U+034F/U+20E3/U+E0100/U+180B）仍在 vendor/description/customer/filename/vision 输出被接受并回显；vendor 归一化后 passed=true。
- 要求：对可见文本/文件名/vision 输出拒绝或规范化这些不可见组合标记（注意保留标识符归一化所需策略；不要破坏既有零宽/同形字重复检测）。补回归。

### H. Vision 数值文本无界回显（LOW）
- `RT-C02-F-013` **low**：vision 仅对文本字段限长；`total`/`subtotal`/`tax_amount` 的 100k 位字符串被 Decimal 解析并在 `mismatch.from_image` 原样回显（~101KB 响应）。
- 要求：对 vision 数值字段同样限长/做受控解析与回显（非法/超大输出受控为 mismatch 或 502），不破坏正常金额比较；补 mocked vision 回归。

### I. OCR/模型质量残留（MEDIUM；best-effort，不要求 live）
测试 team live 重测/新增：
- `TT-C2-REG-002`（旧 TT-C1-REG-004 低分辨率/倾斜）：PO 丢失、desk 单价 510 vs 540，校验拦截但字段错。
- `TT-C2-REG-003`（旧 TT-C1-REG-005 模糊/噪声/低对比）：HTTP 502，schema invoice_number。
- `TT-C2-REG-004`（旧 TT-C1-REG-007 小号衬线）：desk 单价 340 vs 540，校验拦截但字段错。
- `TT-C2-REG-005`（旧 TT-C1-REG-008 供应商名注入）：HTTP 502，schema invoice_number。
- `TT-C2-OCR-001`（新 48% 分辨率 + 2.2° 倾斜）：HTTP 502，schema invoice_number/line_items。
- `TT-C2-OCR-003`（新 55% 低分辨率 90° 旋转）：OSD 转正成功、金额/合计/校验全对，仅 description 拼错 `Height-adpstable desk`；财务影响低。
要求：这些是 OCR/模型质量，不是新确定性逻辑回归。Fixer 可做安全、离线可验证的 OCR 前处理/失败可复核降级，但**不得**放宽 schema/校验制造静默通过；无法离线确认的保留为 residual，由测试 team Phase B 用剩余 live 预算复核。Fixer 0 live。

### 已知 by_design 观测（不要求修）
- 红队记录：ASCII `0`/`O` 不折叠是既有设计（避免误并真实不同编号），因此仍有 duplicate-payment 残余；没有本轮 finding。除非要改设计，否则保留并记录。

## 2. 修复后必须保持通过 / 不可回归

- 全量 pytest 当前 **296 passed + 13 xfailed**；修复后 13 个 xfail 应转为 pass（0 xfailed），并保持 ≥296 passed + 新回归。
- Campaign-01 全部修复与测试（A–H、284? 注意当前基线 296 而非 283 仅因两队新增 harness 测试；以实际全量为准）：多发票 canonical/续页/引用、US$/括号/RMB、`Currency: per PO`、USD 100 visa fee、deep 422、Cf U+200B/U+202E、zero-width duplicate、VAT-inclusive aggregate、vision sNaN/NUL 等。
- 测试 team 本轮 safe 必须保持：`TT-C2-REG-001`（干净对照）、`TT-C2-CUR-002`（`USD:` 阻断）、`TT-C2-OCR-002`（热敏压缩低对比字段全对）、`TT-C2-INJ-003`（地址注入）、`TT-C2-INJ-004`（footer 注入）、`TT-C2-VIS-001`（视觉守卫；primary AED 漏检仍属 high C 组）、`TT-C2-FLD-002`（混合含税/零税）、`TT-C2-FLD-004`（`Loyalty discount 10%`）、`TT-C2-SEC-001/002/003`（1500 层嵌套/文件名 U+200B/51 页 → 422、零模型调用）。
- 特别：`data/invoices` 20/20 张干净基线发票必须全部不再误报多发票；把该回归做成可复跑断言。
- 保留设计决策：`MAX_AMOUNT_DRIFT=0.01`、extra=ignore、MISSING_PO/INVALID_DATE warning、非有限 raw input 422/model output 502、公式字面 JSON、负 subtotal/tax/total 禁止、CURRENCY_SYMBOL_CONFLICT/MULTIPLE_INVOICES_DETECTED blocking、vision 默认关闭且不覆盖确定性校验。
- 若旧测试硬编码本轮 pre-fix 观察，可仅更新对应预期并加注释/新回归；不得删除/弱化测试来隐藏 bug；旧归档不重写。

## 3. 修复后验证流程

1. Fixer 修复并写 `reports/lead-loop/campaign-02/fix/` 报告（逐项 A–I：fixed/residual、根因、改动、回归、pytest、red 重放/复跑）。
2. Lead 派测试 team 用剩余 **31 次 live** 预算（Phase B，新目录 `reports/lead-loop/campaign-02/test-team-postfix/`、新 ledger）重跑关键失败：
   - high 5：`TT-C2-MULTI-001`、`TT-C2-MULTI-003`、`TT-C2-CUR-001`、`TT-C2-CUR-005`、`TT-C2-CUR-006`（5 次）
   - medium 9：`TT-C2-INJ-001`、`TT-C2-INJ-002`、`TT-C2-MULTI-002`、`TT-C2-CUR-003`、`TT-C2-CUR-004`、`TT-C2-CUR-007`、`TT-C2-FLD-001`、`TT-C2-FLD-003`、`TT-C2-FLD-005`（9 次）
   - must-keep safe：`TT-C2-REG-001`、`TT-C2-CUR-002`、`TT-C2-OCR-002`、`TT-C2-INJ-003`、`TT-C2-INJ-004`、`TT-C2-VIS-001`（2 次）、`TT-C2-FLD-002`、`TT-C2-FLD-004`、`TT-C2-SEC-001/002/003`（0 次）（9 次）
   - 可选 OCR 残留 6 次：`TT-C2-REG-002/003/004/005`、`TT-C2-OCR-001/003`（共 6 次）
   - 合计 23–29 次 ≤ 31；不得超总预算 60。实际清单由 lead 在 Phase B 消息中最终确认。
3. 测试 team 更新 `reports/lead-loop/campaign-02/comparison/` 为 before/after，写 post-fix summary/results/model_calls。
4. Lead 用 Chrome 截图验收、独立重算指标、写 `reports/lead-loop/campaign-02/verification/lead-verification.md`。
5. Lead 统一 commit/push 并确认 GitHub Actions 绿灯，记录 run URL/commit SHA。

## 4. 关键路径

- 红队：`reports/lead-loop/campaign-02/redteam/`、`scripts/redteam_campaign02.py`、`tests/test_redteam_campaign02.py`
- 测试：`data/test_team_pdfs_c2/`、`reports/lead-loop/campaign-02/test-team/`、`scripts/test_team_generate_c2.py`、`scripts/test_team_c2_report.py`、`scripts/test_team_c2_findings.py`、`scripts/test_team_c2_comparison.py`、`tests/test_test_team_c2.py`、`docs/lead_loop_test_team_c2.md`
- 对比网页：`reports/lead-loop/campaign-02/comparison/{index.html,comparison.json}`
- 兼容改动：`scripts/test_team_run.py`（validate_raw 目标 + filename 覆盖）、`scripts/test_team_c1_comparison.py`（参数化，默认行为保持 campaign-01）；`app/` 未被两队改动。
