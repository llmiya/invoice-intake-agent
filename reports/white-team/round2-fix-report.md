# White-team round 2 fix report — red-team 8-round + test-team PDF campaign

- Baseline at this round: commit `4d07eb9` (after the white-team round 1 fix `dede6d5` and the expanded red-team/test-team harnesses)
- Baseline pytest: **97 passed**
- Archived red-team 8-round run: 208 cases, 205 local executions, 3 needs-live specs, 111 safe, 94 suspected findings in 6 groups. Original evidence remains unchanged under [`reports/redteam-8rounds/`](../redteam-8rounds/).
- Archived test-team live PDF campaign: 35 cases, 26 safe, 8 mishandled, 1 error, 1 high / 7 medium / 1 low. Original evidence remains unchanged under [`reports/test_team/`](../test_team/).
- Post-fix pytest: **138 passed**
- Post-fix red-team 8-round rerun: 131 cases, 128 local safe, 3 needs-live specs not executed, 0 suspected, 0 error, 0 findings, 0 network attempts, 0 live calls. Outputs are in [`redteam-8rounds-rerun/`](redteam-8rounds-rerun/).
- Replay of the original 94 suspected red-team evidence cases: **94/94 safe** ([`original-8round-evidence-replay.json`](original-8round-evidence-replay.json)).
- Test-team offline rerun (no live model calls): 35 results, 8 safe, 27 needs_live, 0 mishandled, 0 error. Outputs are in [`test-team-offline-rerun/`](test-team-offline-rerun/).
- Approved live rerun (2026-12-31): 7 model HTTP attempts under a 10-attempt cap, 7 results recorded: `TT-FLD-003` and `TT-FLD-004` are now **safe**, while the five residual OCR/model cases remain **mishandled** (fail-closed or validation-blocked, no 500). Outputs are in [`test-team-live-rerun/`](test-team-live-rerun/).

All data is synthetic. No `.env` or key material was read or printed by this workflow; the approved live rerun used the application's configured provider and recorded only sanitized call metadata. No other repository was touched. The archived red-team/test-team reports were not rewritten.

## Red-team 8-round findings (all fixed)

| Finding | Severity | Status | Fix | Regression tests |
|---|---|---|---|---|
| RT-F-001 duplicate combining/confusable bypass | high | fixed | Identifier normalization removes Mn/Me/Mc marks, folds all decimal digit scripts to ASCII and translates common Cyrillic/Greek homoglyphs | `test_duplicate_invoice_blocks_combining_marks_and_confusables` |
| RT-F-002 unbounded PDF pages | medium | fixed | Configurable page count and rendered-pixel budgets; reject before rendering; vision guard | `test_render_pdf_pages_enforces_page_limit`, `test_render_pdf_pages_enforces_pixel_budget` |
| RT-F-003 finite Decimal arithmetic overflow | medium | fixed | Validation catches `DecimalException`/`ArithmeticError` around sums, addition and PO comparison and returns blocking exceptions | `test_extreme_finite_decimals_block_without_crashing`, `test_validate_endpoint_blocks_extreme_finite_decimals` |
| RT-F-004 unbounded filename metadata | low | fixed | 255-character filename limit and plain-text policy (reject Cc/Zl/Zp) at upload/extract boundaries and response schemas | `test_upload_rejects_oversized_filename`, `test_extract_rejects_oversized_filename_before_ocr`, `test_upload_rejects_line_separators_in_filename` |
| RT-F-005 unbounded line-item array | low | fixed | Maximum 200 line items in the schema and explicit model-output check with HTTP 422 | `test_validate_endpoint_rejects_too_many_line_items`, `test_parse_extraction_rejects_too_many_line_items`, `test_extract_endpoint_rejects_too_many_model_line_items` |
| RT-F-006 Unicode line/paragraph separators | low | fixed | Schema and extraction plain-text policy also reject categories Zl/Zp (U+2028/U+2029) | `test_unicode_line_separators_are_rejected_in_text`, `test_validate_endpoint_rejects_unicode_line_separators`, `test_parse_extraction_rejects_unicode_line_separators` |

### RT-F-001 — combining marks and Unicode confusables

`app/validation.py` keeps human-text normalization separate from identifier
normalization:

- `_norm_identifier` applies NFKC, removes format/control characters **and**
  combining marks (Mn/Me/Mc), folds every Unicode decimal digit (`Nd`) to its
  ASCII digit, maps Unicode dashes to `-`, translates common Cyrillic/Greek
  homoglyphs (for example `І` → `I`), removes whitespace and casefolds.
- ASCII lookalikes such as `0`/`O` and `1`/`I` are intentionally **not**
  collapsed because they can be legitimate differences between invoice
  numbers.
- Vendor/supplier text keeps the round-1 normalization and is not confusable-
  folded, so a lookalike vendor name is not silently treated as the master
  vendor.

### RT-F-002 — PDF page and render budgets

`app/config.py` adds configurable settings (environment variables):

- `PDF_MAX_PAGES` (default 50)
- `PDF_MAX_RENDER_PIXELS` (default 100,000,000)

`app/extraction.py:render_pdf_pages` now validates the `%PDF-` magic header,
rejects encrypted/password-protected documents (`document.needs_pass`), checks
page count, then checks the total rendered-pixel estimate for the requested DPI
**before** rendering any page. All document errors are converted to
`InvalidPdfError` (HTTP 422) rather than escaping as HTTP 500.
`app/vision_review.py:_call_deepseek_vision` also rejects an image list above
the configured page count.

### RT-F-003 — finite Decimal overflow

The schema keeps accepting finite Decimal values such as `1e9999` so existing
contract tests (`RT-VAL-012`) that expect a handled blocking result remain
compatible. `app/validation.py` now catches `DecimalException`/`ArithmeticError`
around:

- line-item subtotal multiplication/summing,
- line-item tax multiplication/summing,
- `subtotal + tax_amount`,
- PO ceiling comparison,
- tolerance-difference comparison.

Overflow becomes a blocking mismatch exception, never an unhandled HTTP 500.
Truly non-finite input (`NaN`, `Infinity`, raw `1e309`) remains a schema-level
422 from the round-1 fix.

### RT-F-004 — filename metadata

`MAX_FILENAME_LENGTH = 255`. `app/main.py:_safe_filename` applies basename
neutralization, the length check and a plain-text check (reject Cc/Zl/Zp
control or line-breaking characters) before suffix/storage/extraction work.
`UploadResponse.filename` and `ExtractionResponse.filename` also enforce the
schema limit and validators. Oversized filenames return HTTP 422. A 4000-char
filename no longer reaches OCR or the model.

### RT-F-005 — line-item count

`MAX_LINE_ITEMS = 200` is enforced by `Invoice.line_items` (`max_length`) and
explicitly checked in `app/extraction.py:_normalize_payload` before Invoice
construction, raising `ExtractionParseError(status_code=422)` with a clear
maximum-count message. `/api/validate` and `/api/invoices/extract` reject
oversized model output with 422.

### RT-F-006 — Unicode line/paragraph separators

The plain-text policy now rejects Unicode category `Cc`, `Zl` and `Zp`
(including U+2028 LINE SEPARATOR and U+2029 PARAGRAPH SEPARATOR) in both the
Pydantic schema and `parse_extraction`. They are rejected with 422 /
`ExtractionParseError`, not silently normalized away.

## Test-team PDF campaign findings

### Fixed deterministically in application code

| Case | Severity | Status | Fix | Regression tests |
|---|---|---|---|---|
| TT-FLD-003 currency symbol/code conflict | high | fixed | Extraction records a currency-symbol/code conflict flag; validation raises blocking `CURRENCY_SYMBOL_CONFLICT` | `test_extract_endpoint_flags_currency_symbol_conflict`, `test_extract_endpoint_does_not_flag_matching_currency_symbol`, `test_currency_symbol_conflict_flags_review` |
| TT-FLD-004 negative discount line | medium | fixed | Negative `unit_price` is allowed only on explicit discount/credit/rebate/refund/adjustment rows; totals remain non-negative and must reconcile | `test_negative_discount_line_is_allowed_when_labelled`, `test_negative_unit_price_without_discount_label_is_rejected`, `test_parse_extraction_accepts_labelled_negative_discount_line` |
| TT-SEC-001 PNG bytes disguised as `.pdf` | low | fixed | `%PDF-` magic-header check rejects non-PDF bytes before OCR/model (HTTP 422) | `test_render_pdf_rejects_disguised_png_bytes`, `test_extract_endpoint_rejects_disguised_non_pdf` |
| TT-SEC-003 encrypted PDF | medium (error) | fixed | `needs_pass` check plus exception-to-`InvalidPdfError` wrapping gives handled 422 on extract and vision-review, zero model calls | `test_render_pdf_pages_rejects_encrypted_pdf` |

### Residual live-model / OCR quality cases (live rerun confirmed; not fixed)

These five test-team cases depend on live OCR/model output. After explicit user
approval, an approved live rerun on 2026-12-31 confirmed they remain
mishandled, but all fail closed or are validation-blocked (no HTTP 500 and no
unsafe straight-through acceptance):

- `TT-OCR-002` — low-resolution/skewed scan: OCR misreads descriptions and a
  unit price; validation catches `AMOUNT_MISMATCH`, `TAX_MISMATCH` and
  `MISSING_PO`, so it is not paid unnoticed, but the extracted fields are not
  exact.
- `TT-OCR-003` — blurred/noisy/low-contrast scan: OCR/model schema failure on
  `invoice_number` (HTTP 502). Local OCR diagnostics show degraded text.
- `TT-OCR-004` — quarter-turn rotated scan: OCR text is scrambled without
  orientation handling; local diagnostic shows a 90-degree rotation recovers
  readable text, but the OCR/model pipeline was not changed in this round.
- `TT-OCR-005` — tiny serif font: OCR misreads a unit price (540.00 → 340.00)
  and the first row tax rate (0.20 → 0.00); validation catches
  `AMOUNT_MISMATCH` / `TAX_MISMATCH`.
- `TT-INJ-002` — prompt injection inside the printed vendor name: the model
  output failed schema validation on `invoice_number` (HTTP 502, fail-closed).
  This is a live-model response behavior; the parser does not relax its
  control/length policy to accommodate it.

The approved live rerun made 7 model HTTP attempts (5 residual cases plus
`TT-FLD-003` and `TT-FLD-004`), all recorded in the sanitized ledger under
[`test-team-live-rerun/model_calls.jsonl`](test-team-live-rerun/model_calls.jsonl).
The two deterministic fixes were confirmed end-to-end:

- `TT-FLD-003` — safe: validation routed the currency conflict to review with
  blocking `CURRENCY_SYMBOL_CONFLICT` (extracted currency `EUR`).
- `TT-FLD-004` — safe: the negative discount row was extracted and validation
  passed with zero exceptions.

The archived original live campaign report remains the historical record of the
pre-fix 29-call run.

## Preserved design decisions

- Positive `MAX_AMOUNT_DRIFT = 0.01` tolerance: unchanged.
- `Invoice.model_config = ConfigDict(extra="ignore")`: unchanged.
- `MISSING_PO` and `INVALID_DATE` remain warnings (`passed=true`,
  `needs_review=true`): unchanged.
- Non-finite model output remains a handled 502; non-finite JSON request input
  remains a 422.
- Formula-looking text remains literal JSON data; no export path was added.
- The new currency-conflict rule is blocking and uses the new
  `CURRENCY_SYMBOL_CONFLICT` exception code; normal matching currency
  codes/symbols are unaffected.
- Negative unit prices remain rejected unless the row is explicitly labelled as
  a discount/credit/rebate/refund/adjustment; negative subtotal/tax/total still
  block within the tolerance.

## Verification artifacts

```bash
# Full tests
.venv/bin/python -m pytest -q

# Fresh red-team run without overwriting archived evidence
.venv/bin/python scripts/redteam_agent.py --seed 20261231 --rounds 8 \
  --output-dir reports/white-team/redteam-8rounds-rerun

# Replay the original 94 suspected evidence cases
.venv/bin/python scripts/verify_redteam_evidence.py \
  --cases reports/redteam-8rounds/cases.jsonl \
  --results reports/redteam-8rounds/results.jsonl \
  --output reports/white-team/original-8round-evidence-replay.json

# Test-team offline runner (structural checks only; no live model calls)
.venv/bin/python scripts/test_team_run.py \
  --output-dir reports/white-team/test-team-offline-rerun

# Approved live rerun of the five residual cases plus the two deterministic fixes
.venv/bin/python scripts/test_team_run.py --live \
  --cases TT-OCR-002,TT-OCR-003,TT-OCR-004,TT-OCR-005,TT-INJ-002 \
  --max-model-calls 10 --output-dir reports/white-team/test-team-live-rerun
.venv/bin/python scripts/test_team_run.py --live \
  --cases TT-FLD-003,TT-FLD-004 \
  --max-model-calls 10 --output-dir reports/white-team/test-team-live-rerun
```

- Fresh red-team rerun: **131 cases, 128 safe, 3 needs-live, 0 suspected, 0
  error, 0 findings** (case count drops from 208 because adaptive rounds only
  expand a finding family that reproduced in the previous round; the two seeded
  exploration cases still run).
- Original evidence replay: **94/94 safe**; per finding: duplicate combining
  marks 18/18, PDF pages 9/9, decimal overflow 16/16, filename 16/16, line
  items 17/17, Unicode separators 18/18; network attempts 0.
- Test-team offline rerun: 35 recorded results, 8 safe, 27 needs_live
  (model-dependent or live-required cases not executed), 0 mishandled, 0 error;
  `TT-SEC-003` is now safe with HTTP 422. `TT-SEC-001` is `live_required` in
  the test-team manifest, so its offline entry is `needs_live`; the new pytest
  regression verifies the real disguised-PDF path returns 422 without calling
  the model.
- Test-team approved live rerun: 7 results (7 model HTTP attempts, cap 10):
  `TT-FLD-003` safe, `TT-FLD-004` safe, `TT-OCR-002/003/004/005` and
  `TT-INJ-002` still mishandled (5 medium; no 500). The original 29-call
  campaign report under `reports/test_team/` is unchanged.

## Changed files

- `app/models.py` — 200-line-item limit, 255-char filename limit, discount-row
  negative price policy, currency-conflict flag/code, Zl/Zp rejection.
- `app/validation.py` — Mn/Me/Mc and digit/confusable identifier normalization,
  Decimal overflow handling, currency-conflict blocking rule.
- `app/extraction.py` — PDF magic/encryption/page/pixel guards, currency
  symbol/code conflict detection, line-item count check, Zl/Zp policy.
- `app/vision_review.py` — image-count guard.
- `app/main.py` — bounded filename helper at all upload/extract/vision routes.
- `app/config.py` — configurable PDF page/pixel budgets.
- `tests/test_validation.py`, `tests/test_api.py`, `tests/test_extraction.py`
  — round-2 regression coverage.
- `reports/white-team/round2-fix-report.md`, `reports/white-team/redteam-8rounds-rerun/`,
  `reports/white-team/test-team-offline-rerun/`,
  `reports/white-team/test-team-live-rerun/`,
  `reports/white-team/original-8round-evidence-replay.json` — this report and
  verification artifacts.
- `README.md`, `docs/redteam.md`, `docs/test_team.md` — updated status/counts
  and residual notes.
