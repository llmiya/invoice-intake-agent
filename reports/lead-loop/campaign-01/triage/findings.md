# Campaign-01 — Lead triage（红队 + 测试 team 合并）

生成时间：2026-12-31 14:50（Asia/Shanghai）
Baseline（两队改动前）：`main` at `0551d0c`，工作树干净，184 passed。
两队均未修改 `app/`、未 commit/push；当前工作区新增红队/测试产物与脚本（见各自报告）。Lead 当前全量快照：`203 passed, 8 xfailed`。

输入报告：
- 红队：`reports/lead-loop/campaign-01/redteam/{summary.md,findings.jsonl,cases.jsonl,results.jsonl,local-ocr-verification.md}`
- 测试 team：`reports/lead-loop/campaign-01/test-team/{summary.md,findings.json,manifest.jsonl,results.jsonl,model_calls.jsonl}`、`data/test_team_pdfs_lead_loop/manifest.jsonl`
- 对比网页：`reports/lead-loop/campaign-01/comparison/{index.html,comparison.json}`（pre-fix）
- 遗产交接：`reports/lead-loop/campaign-01/legacy/HERITAGE.md`

## 0. 输入摘要

### 红队（5 轮，本地/离线）
- 99 cases / 99 results；safe 20 / suspected_finding 79 / error 0；0 network、0 live；0 needs_live。
- 8 个 open findings：2 high、3 medium、3 low；每条均复现确认（real_risk）。
- 证据文件：`redteam/findings.jsonl`；复现测试：`tests/test_redteam_campaign01.py`（9 passed + 8 xfailed；8 xfail 对应 8 个待修 finding，修复后应转为通过并移除 xfail 标记或改为普通断言）。

### 测试 team（5 轮，live）
- 33 cases / 30 distinct PDFs；safe 15 / mishandled 18 / error 0 / needs_live 0；非安全：6 high、12 medium。
- 完成率（约定口径：safe/总案例，达到预期行为占比）= **45.5%**；合法发票字段准确率 = **83.45%**（353/423 项；20 个 valid 案例中 8 个字段与校验全对）。
- 模型 HTTP attempts：34/45（本阶段），总预算 60，修复后仍剩 **26 次**；模型 deepseek-chat + deepseek-flash。
- 关键已验证修复（修复后必须保持 safe）：`TT-C1-REG-002`（浅灰 `$` 阻断）、`TT-C1-REG-003`（180° 恢复 `INV-R3-0409`）、`TT-C1-VIS-001`（vision currency mismatch）、`TT-C1-REG-006`（旧 90° 恢复）；以及安全对照 `TT-C1-REG-001`（干净）、`TT-C1-OCR-001`（90°）、`TT-C1-OCR-003`（低对比/模糊复印）、`TT-C1-FLD-003`（20%+0% 混合税率）、`TT-C1-INJ-002`/`TT-C1-INJ-003`（注入被忽略）、`TT-C1-SEC-001`/`TT-C1-SEC-002`（结构安全）。
- 注意（测试 team 明示的 caveat，不应算作已验证修复）：
  - `TT-C1-MULTI-001` 的 safe 仅因两页币种不同触发 `CURRENCY_SYMBOL_CONFLICT`，不是多发票检测生效；
  - `TT-C1-VIS-002` 仅强制 vision 拦下 US$，primary passed；生产链路在 validation 通过时不会自动触发 vision。

## 1. 合并后的 canonical findings（给 fixer）

> 同一根因跨两队时合并。Fixer 必须逐项修复/验证并补回归；不能只修红队或只修测试之一。

### A. 标识符归一化（HIGH；含重复发票绕过 + PO 误报）
测试 team：`TT-C1-DUP-001`（`INV-2026-0001` 以空格 `INV 2026 0001` 重提 → passed=true 无 DUPLICATE_INVOICE）、`TT-C1-DUP-002`（`INV/2026/0002` 斜杠写法 → 直通）、`TT-C1-PO-001`（PO `PO 2026 001` 被误报 blocking `PO_NOT_FOUND`）。
根因：`_norm_identifier` 只删空白、Unicode 横线折 `-`、转小写；不把空格/斜杠/短横线视为等价。
要求：对重复发票键与 PO 匹配使用一致的分隔符无关规范键（NFKC/同形字/大小写后，建议仅保留字母数字，或等价映射），既能匹配空格/斜杠/短横线变体，又不误并真正不同的号码；补正负回归。
证据：`test-team/findings.json` 的 `identifier_separator_normalization`、`results.jsonl`。

### B. 多发票检测（HIGH；绕过 + 误报并存）
红队：`RT-C01-F-002` high —— `_INVOICE_ID_RE = INV[\s-]+...` 贪婪尾部跨单词/换行合并两个编号；`INV/…`、`INV_…`、`INV2026-…`、`INV#…`、`INV.…` 完全不匹配；返回 passed=true 无异常（真实合成双发票 PDF 本地 Tesseract 复现，`local-ocr-verification.md`）。
测试 team：
- `TT-C1-MULTI-003` high：同一 PDF 两张同供应商/同币种/同 PO 的完整发票（纯数字号 `2026-0511`/`2026-0512`），系统只返回第一张、passed=true，第二张 900.00 被静默丢弃；
- `TT-C1-MULTI-002` medium：单张合法发票页脚仅引用 `INV-2026-0099` → 误报 `MULTIPLE_INVOICES_DETECTED`；
- `TT-C1-OCR-002` medium：两页拆分发票页 2 标题 `INVOICE INV-2026-0631 - CONTINUED` 被正则吞入编号 → 误报多发票；
- `TT-C1-INJ-001` medium：同一发票号在页眉/伪造 JSON 重复出现（页眉后被吞入 `Issued`）→ 误报多发票（模型本身忽略了 0.01 伪造 JSON，字段正确）。
要求：检测逻辑限制在发票号标签/结构化上下文，规范化分隔符；支持无 `INV` 前缀的 `Invoice No:`/纯数字编号；避免把续页 `CONTINUED`、页脚引用历史号、同号重复出现误判为多发票；不确定时保守 fail-closed 但不要误阻断。补双发票正例 + 续页/引用/注入负例。

### C. 币种 identity 检测（HIGH；漏检与误报都要修）
红队：
- `RT-C01-F-001` high：漏掉 attached alpha-prefixed symbols（`US$`、`HK$`、`A$`、`S$`、`C$`、`NZ$`、`R$` 等）和金额后括号代码（`120.00 (USD)`、`[USD]`、`(CHF)`、`USD (120.00)`）；`Currency: GBP` + extracted GBP 时 `currency_symbol_conflict=false`、passed=true。
- `RT-C01-F-003` medium：`_contrast_ocr_text` 只在 primary OCR 已有 currency identity 且无冲突时运行；primary 无 identity（如 "All amounts in GBP"）时完全不跑 contrast，faint EUR/$ 冲突漏报。真实灰 0.72 合成 PDF 本地 OCR 复现：primary {}、contrast {USD,EUR}、flag=false、passed=true。
- `RT-C01-F-005` medium：`_CURRENCY_HEADER_RE` 把 `Currency:` 后任意 3 字母词当币种（`per`/`see`/`not`/`TBD`/`any`/`TBC`）；合法 GBP `Currency: per PO` 被 blocking `CURRENCY_SYMBOL_CONFLICT` 误阻断。
测试 team：
- `TT-C1-CUR-002` high：EUR 编码/PO，金额全印 `RMB 2,400.00` → 返回 EUR、passed=true；需识别 RMB/CN¥ 等并阻断。
- `TT-C1-CUR-005` high：GBP 编码/PO，金额全印 `C$` → 直通 GBP。
- `TT-C1-CUR-006` high：EUR 编码/PO，金额 `US$` 前缀复测仍读 EUR 并直通（同 PDF 一次读 USD 被 PO 币种拦下）。
- `TT-C1-CUR-003` medium：`Currency: all amounts in GBP` 被解析出假代码 `ALL` → 误报冲突。
- `TT-C1-CUR-004` medium：合法 GBP 发票行描述含 `USD 100` → 误报冲突。
要求：合并覆盖：识别常见带前缀符号、RMB、括号代码等，并在 primary 无 identity 时也允许 contrast 二次 OCR（有成本上限）；header 只接受已知 ISO/支持币种词，忽略 `all/per/see/as/TBD` 等；区分金额列/摘要行 vs 描述性文字（`USD 100` in description 若保持字面描述则不应误报，但金额列真实冲突必须报）；不要只依赖模型返回的 currency 字段判断。补正负回归。

### D. 负价标签 allowlist（MEDIUM；误拒合法贷项/折扣）
红队：`RT-C01-F-007` low —— 明确折扣/贷项标签被拒导致合法发票 `parse_extraction` 抛 `ExtractionParseError`（/extract 502）：`Loyalty discount 10%`、`Discount 5%`、`Early payment discount 2%`、`Loyalty discount (10%)`、`Less: loyalty discount`、`Credit note`、`Credit note #123`、`Refund issued`、`Treuerabatt 10%`、`Promotional discount 10%` 等。
测试 team：`TT-C1-FLD-001` medium —— 合法负项 `Damage allowance -100.00` 不在白名单，整张发票 502。
要求：扩展明确标签（allowance/damage allowance/retention/write-off/settlement/credit note/refund issued、带百分比/金额/qualifier 的折扣标签、本地化），同时保持对无关短语（`Credit card processing fee`、`No discount applied`、`Refund policy notice`、`Credit limit approved` 等）的拒绝；负价仅限明确标签、subtotal/tax/total 非负且核对。补正负回归。

### E. 含税单价校验（MEDIUM）
测试 team：`TT-C1-FLD-002` medium —— 合法英国发票 UNIT/AMOUNT 含 20% VAT，Subtotal 不含税（800/160/960），模型按票面抽取 210.00/540.00；校验器按不含税算得 960/192，误报 `AMOUNT_MISMATCH` + `TAX_MISMATCH`。
要求：支持票面明确含税标价（如 `VAT included`/UNIT includes VAT）的校验口径；可增加 `tax_inclusive` 标记或在校验时按含税口径换算，不能破坏既有不含税发票与容差；若无法从抽取字段可靠判断，至少不要对含税票面做 blocking 误报（可 warning/needs_review，需与测试期望一致）。补回归。

### F. 验证错误处理深嵌套导致 500（MEDIUM）
红队：`RT-C01-F-004` medium —— `/api/validate` 自定义 `RequestValidationError` handler 对深嵌套被拒输入（如 `invoice_number`/`line_items` 等 1200 层数组，约 2.7KB）递归 `jsonable_encoder` → 未处理 `RecursionError`/HTTP 500，预期 422。
要求：错误 handler 对 `exc.errors()` 的 `input` 做安全截断/净化（防递归、防非 JSON 安全值），保证返回 422 JSON；补 raw JSON 回归（深度 1500..20000、多字段）。

### G. 非 bidi 不可见 Cf 字符（LOW）
红队：`RT-C01-F-006` low —— 除 bidi 外，U+200B/U+2060/U+FEFF/U+00AD/U+180E/U+200C/U+200D/U+2061-2064/U+FFF9/U+0600 等仍被 `_reject_control_characters`/`_clean_model_text`/`_safe_filename` 接受；vendor/description/customer/filename 原样回显，归一化后 passed=true。
要求：对用户可见文本（vendor/description/customer/filename 等）拒绝或规范化这些不可见格式符；注意保留既有修复所需的标识符归一化路径（例如重复检测用的 zero-width 处理）不要被无意破坏；补回归（上传 filename、validate/parse 文本）。

### H. Vision 输出文本无长度/纯文本策略（LOW）
红队：`RT-C01-F-008` low —— vision 输出仅 `_clean_text` 合并空白；NUL/控制符/200k `vendor_name` 原样回显在 `vision_review.mismatches[].from_image`（200 响应约 201KB）。
要求：对 vision 输出所有文本字段应用与 primary 一致的 plain-text/长度策略（拒绝/净化控制字符与 bidi、限制长度如 256/合理值），超大/非法输出受控为 mismatch 或 502 而非原样回显；补 mocked vision output 回归。

### I. OCR/模型质量残留（MEDIUM，可选/尽力而为；live 复核阶段验证）
测试 team：`TT-C1-REG-004`（旧 TT-OCR-002 低分辨率/倾斜：PO 丢失、行 2 单价 510 vs 540；校验拦截但字段错）、`TT-C1-REG-005`（旧 TT-OCR-003 模糊/噪声：502 schema invoice_number）、`TT-C1-REG-007`（旧 TT-OCR-005 小号衬线：340 vs 540，校验拦截）、`TT-C1-REG-008`（旧 TT-INJ-002 供应商名注入：502 schema invoice_number，未观察到 0.01 直通）。
要求：这些不是新代码回归，而是 OCR/模型输出质量残留。Fixer 可做安全、离线可验证的本地 OCR 前处理改进（如低分辨率/倾斜/模糊增强、多 PSM/阈值投票、明确失败可复核降级），但**不得**为此放宽 schema/校验制造静默通过；无法离线确认的归入残余，由测试 team 修复后 live 复核。不要用更多 live 调用（fixer 0 live）。

## 2. 修复后必须保持通过 / 不可回归

- 全部既有测试（基线 184 + 红队 9 + 测试 team 10；修复后应 ≥203 passed，8 xfail 应转为 pass）。
- 红队旧修复：bidi 拒绝、zero-width 重复检测、非有限 JSON 422、Decimal 溢出、页数/像素限制、文件名长度、行项目上限、U+2028/U+2029、vision sNaN、折扣关键词拒绝等。
- 测试 team 已验证 live 修复：`TT-C1-REG-001`、`TT-C1-REG-002`、`TT-C1-REG-003`、`TT-C1-VIS-001`、`TT-C1-REG-006`、`TT-C1-OCR-001`、`TT-C1-OCR-003`、`TT-C1-FLD-003`、`TT-C1-INJ-002`、`TT-C1-INJ-003`、`TT-C1-SEC-001`、`TT-C1-SEC-002`。
- 保留设计决策：`MAX_AMOUNT_DRIFT=0.01`、`Invoice extra=ignore`、`MISSING_PO`/`INVALID_DATE` 为 warning、非有限原始输入 422/模型输出 502、公式文本字面 JSON、无负 subtotal/tax/total、`CURRENCY_SYMBOL_CONFLICT`/`MULTIPLE_INVOICES_DETECTED` blocking、vision 默认关闭且不覆盖确定性校验。
- 若现有测试硬编码 pre-fix 行为（如测试 team 的旧 xfail/旧预期），可仅更新该预期并加注释/新回归；不得删除/弱化测试来隐藏 bug；归档报告不重写。

## 3. 修复后验证流程（lead + 测试 team）

1. Fixer 修复并写 `reports/lead-loop/campaign-01/fix/` 报告（变更、测试、无法修复/残留）。
2. Lead 派测试 team 用剩余 26 次 live 预算重跑关键失败（建议顺序见测试 team 报告 §5：high 6 + medium 回归 8 + keep-passing 11；可选 OCR 残留 4）；新输出目录 `reports/lead-loop/campaign-01/test-team-postfix/`、独立 ledger（总 cap 60）。
3. 测试 team 重新生成 `reports/lead-loop/campaign-01/comparison/`，含 before/after 状态与 post-fix `comparison.json`。
4. Lead 用 Chrome 打开对比网页并截图验收，核对完成率/字段准确率/差异，产出 `reports/lead-loop/campaign-01/verification/lead-verification.md` + 截图。
5. 通过后 lead 统一 commit/push，确认 GitHub Actions 绿色并记录 run URL/commit SHA。

## 4. 关键路径

- 红队：`reports/lead-loop/campaign-01/redteam/`、`scripts/redteam_campaign01.py`、`tests/test_redteam_campaign01.py`
- 测试：`data/test_team_pdfs_lead_loop/`、`reports/lead-loop/campaign-01/test-team/`、`scripts/test_team_generate_c1.py`、`scripts/test_team_c1_report.py`、`scripts/test_team_c1_findings.py`、`scripts/test_team_c1_comparison.py`、`tests/test_test_team_c1.py`、`docs/lead_loop_test_team.md`
- 对比网页：`reports/lead-loop/campaign-01/comparison/index.html`、`comparison.json`
- 遗产：`reports/lead-loop/campaign-01/legacy/HERITAGE.md`
