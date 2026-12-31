# Lead-loop campaign-02 — fixer report

- Date: 2026-12-31 (Asia/Shanghai)
- Baseline: `main` at `5cbed8d` (campaign-01 accepted); at fixer start the
  red/test-team campaign-02 artifacts were present and the full suite was
  **296 passed + 13 xfailed** (13 xfail repros for the 13 open red findings).
- Scope: canonical triage `reports/lead-loop/campaign-02/triage/findings.md`
  (red team: 153 local cases / 13 findings; test team: 31 live PDF cases /
  5 high + 15 medium mishandled).
- Constraints honored: **0 live DeepSeek/vision calls, 0 external network, no
  `.env`/key read or print, synthetic data only, no commit/push**. Archived
  reports under `reports/lead-loop/campaign-01/`, `reports/lead-loop/campaign-02/{redteam,test-team,comparison}/`
  and older `reports/redteam*` / `reports/test_team*` / `reports/white-team*`
  were not modified.

## Finding status

| Triage item | Cases / findings | Status | Root cause and fix |
|---|---|---|---|
| A. Multi-invoice detection | `RT-C02-F-003`, `F-005`, `F-006`, `F-009`, `F-011`; `TT-C2-MULTI-001/002/003`, `TT-C2-INJ-001/002` | **FIXED** | `app/extraction.py`: label regex now only accepts real identifier tokens containing a digit (so prose `with/and/of` no longer become IDs; clean baseline 20/20 unflagged), supports `Invoice ref:`, `Invoice #/ID`, `Document No:`, `Bill No:`, `Tax Invoice no.` and title-adjacent numeric forms; reference filtering is based on clear prose references only (`Replaces invoice`, `See invoice`, `Credit note for`, `Payment of invoice`, `This invoice corrects invoice`, `For details see`, `Please check/quote invoice`, `activity from invoice`, cross-line `Replaces invoice\nINV-…`), while `Original/Previous/Replacement/Paid/Against/As per/Related/For reference/Prior/Settled invoice` second headers are still counted; optional leading `INV` and separator variants de-duplicate the same number; multi-invoice detection now runs over primary + contrast OCR text. |
| B. Currency identity detection | `RT-C02-F-001`, `F-004`, `F-008`; `TT-C2-CUR-001/003/004/005/006/007` (plus keep-safe `CUR-002`) | **FIXED** | `app/extraction.py`: added full ISO 4217 code set (incl. KRW/THB/ZAR/RUB/TRY/AED/SAR/IDR/PHP/VND), prefixed-symbol handling `AUD $`/`CAD $`/`NZD $`/`HKD $`/`SGD $`/`AUD$`/`SG$`/`JP¥`/`UK£`/`RMB¥`, and spelled header aliases (`EURO`, `US Dollar`, `Renminbi`, `British Pounds`, `Euros`, `Pound Sterling`); header/`payable in`/`amounts in` declarations recognized; line-level context classifier keeps symbol-tagged amount columns with trailing prose (`$100 remit`), ignores alphabetic currency mentions in prose/reference descriptions and before the first symbol-tagged amount column on a line, while retaining code/symbol conflicts on actual summary/line-item amount rows. |
| C. Identifier normalization | `RT-C02-F-002` | **FIXED** | `app/validation.py`: `_strip_identifier_marks` removes Hangul fillers U+115F/U+1160/U+3164/U+FFA0 (Lo) in addition to Cf/Cc/Mn/Me/Mc; confusable table adds dotless ı, Ø/ø (zero lookalike), Cyrillic palochka, dental click and Latin iota. Existing zero-width/fullwidth/combining-mark/full-width behavior retained; ASCII 0/O and 1/I remain distinct. |
| D. VAT-inclusive per-line rounding | `RT-C02-F-010`; `TT-C2-FLD-001` | **FIXED** | `app/validation.py`: inclusive calculation now also computes per-line cent-rounded tax and net (`rounded_tax = ROUND_HALF_UP(gross - net)`, `net = gross - rounded_tax`), and accepts an invoice when subtotal and tax reconcile under either the aggregate inclusive pair or the per-line-rounded inclusive pair; existing aggregate 800/160/960 and exclusive logic/tolerances preserved. |
| E. Localized discount labels | `TT-C2-FLD-003`, `TT-C2-FLD-005` | **FIXED** | `app/models.py`: `Skonto`, `Skontoabzug`, `Korting`, `Kortingskorting` accepted (including trailing rate/parenthetical qualifiers); unrelated discount-word phrases still rejected; negative price/total reconciliation rules unchanged. |
| F. Huge integer JSON literal | `RT-C02-F-007` | **FIXED** | `app/extraction.py` `parse_extraction` and `app/vision_review.py` `_parse_vision_json` now catch `(ValueError, RecursionError, UnicodeError)` (including Python's >4300-digit `int` conversion `ValueError`) around `json.loads` and return controlled `ExtractionParseError` / `VisionReviewError` (502), not unhandled 500; non-finite handling unchanged. |
| G. Invisible Mn/Me combining marks | `RT-C02-F-012` | **FIXED** | `app/models.py` defines `INVISIBLE_MARKS` (variation selectors U+FE00–FE0F and U+E0100–E01EF, U+034F, U+20E3, Mongolian variation selectors, Hangul fillers) and rejects them in visible fields/descriptions; `app/main.py` `_safe_filename` rejects them; `app/extraction.py` `_clean_model_text` and `app/vision_review.py` reject them for visible/vision text. Invoice/PO identifiers retain normalization for duplicate detection. |
| H. Vision numeric fields bounded | `RT-C02-F-013` | **FIXED** | `app/vision_review.py`: `subtotal`/`tax_amount`/`total` must be string/number/null and string values are capped at 64 characters in `_parse_vision_json`; `_clean_decimal` also refuses >64-char inputs. Oversized values raise `VisionReviewError` (controlled 502) with no ~100 KB mismatch echo; normal Decimal comparison unchanged. |
| I. OCR/model-quality residuals | `TT-C2-REG-002/003/004/005`, `TT-C2-OCR-001/003` | **RESIDUAL (not claimed fixed)** | No live calls were permitted. Local Tesseract PSM diagnostics show PSM 3/4 recover several fields on REG-002/REG-004/OCR-001/OCR-003, but changing primary OCR text needs a live A/B against the model and clean-baseline check; REG-003 remains degraded and REG-005 is a live model schema failure. No schema/validation was relaxed. See `ocr-residual-diagnostics.md`. |

## Changed files

Application code (ours):

- `app/extraction.py` — multi-invoice/label/reference/contrast redesign, ISO/currency context classifier, huge-int JSON catch, invisible-mark rejection in model text.
- `app/validation.py` — filler/homoglyph identifier normalization; per-line-rounded VAT-inclusive reconciliation.
- `app/models.py` — localized discount nouns; `INVISIBLE_MARKS` policy for visible vs identifier fields.
- `app/main.py` — filename rejects invisible combining/filler marks.
- `app/vision_review.py` — huge-int JSON catch, invisible marks rejection, numeric string length bounds.

Tests / harness:

- `tests/test_redteam_campaign02.py` — removed `xfail`; 13 finding tests are normal passing assertions.
- `tests/test_lead_loop_c2_fixes.py` — **new**, 112 tests covering A–H.
- `tests/fixtures/clean_baseline_ocr.json` — **new**, local Tesseract OCR of the 20 clean baseline invoices (fixture-based CI regression without requiring Tesseract).
- `redteam/executors.py` — test-isolation fix: executors that mock `ocr_pdf` now also mock `_contrast_ocr_text` to `""` for ordinary mock cases (the dedicated contrast executor still supplies `mock_contrast_text`). Without this, the real sample PDF's OCR leaked a different invoice number into mock controls after multi-invoice detection began using contrast OCR. Harness behavior for contrast finding tests is unchanged.
- `scripts/redteam_campaign01.py` — updated the old observation `RT-C01-OBS-MULTI-REF-001` from "conservative block" to "pass" to match the campaign-02 policy that `Credit note for INV-…` is a reference, not a second invoice (old expected behavior was explicitly superseded by campaign-02 triage). Archived reports untouched.

Docs/evidence (new/updated):

- `README.md`, `docs/test_team.md` — status/test counts and campaign-02 fixer follow-up.
- `reports/lead-loop/campaign-02/fix/fix-report.md` (this file), `fix-report.json`, `pytest.txt`, `test-team-deterministic-replay.json`, `redteam-archived-cases-replay.json`, `clean-baseline-ocr-check.json`, `ocr-residual-diagnostics.md`, `redteam-postfix-rerun/`.
- Preserved test-team compatibility edits already present at fixer start: `scripts/test_team_run.py`, `scripts/test_team_c1_comparison.py`.

## Verification

### Pytest

Final full suite (local, no API key, mocked OCR/model, no network):

```
421 passed, 6 warnings in 46.17s
```

- Baseline at fixer start: **296 passed + 13 xfailed**.
- New file `tests/test_lead_loop_c2_fixes.py`: **112 passed**.
- The 13 formerly xfailed red campaign-02 tests: all pass; **0 xfailed, 0 failed**.

### Red team archive replay / fresh rerun

- Replayed all archived **153** campaign-02 red-team cases (including adaptive
  variants) against the fixed code: **153 safe, 0 suspected, 0 error**, 0
  network/live — `redteam-archived-cases-replay.json`.
- Fresh 5-round local red-team rerun (`--seed 20261231 --rounds 5`): **49 cases,
  49 safe, 0 suspected, 0 error, 0 findings, 0 network/live** —
  `redteam-postfix-rerun/` (smaller because after round 1 has no findings the
  harness only runs exploration cases; the archived 153-case replay covers all
  original evidence).

### Test-team deterministic replay (no live model)

`test-team-deterministic-replay.json` replayed 17 archived cases through the
fixed parser/validator, with flags recomputed from local OCR of the actual
synthetic PDFs:

- Multi: `TT-C2-MULTI-001`, `MULTI-003` → `MULTIPLE_INVOICES_DETECTED`;
  `TT-C2-MULTI-002`, `TT-C2-INJ-001/002` → pass with no exceptions.
- Currency: `TT-C2-CUR-001`, `CUR-002` (USD: colon case), `CUR-005`
  (payable in USD), `CUR-006` → `CURRENCY_SYMBOL_CONFLICT`; `CUR-003/004/007`
  → pass with no exceptions.
- Amounts: `TT-C2-FLD-001` (5×1.00 VAT-inclusive per-line rounded) passes;
  `TT-C2-FLD-003` (Skonto 2%) and `TT-C2-FLD-005` (Korting 2%) parse and pass;
  `TT-C2-FLD-002/004` keep passing.
- These are deterministic replays, not a substitute for the test team's
  approved Phase B live rerun.

### Clean baseline regression

`clean-baseline-ocr-check.json` (local Tesseract 5.5.0):

- `data/invoices` **20/20** invoices: `multiple_invoices_detected = false` for
  all 20 (was 20/20 flagged before fix).
- Currency identities: **0** mismatches vs the known baseline currency; no
  `CURRENCY_SYMBOL_CONFLICT`.
- Offline CI assertion: `tests/test_lead_loop_c2_fixes.py::test_clean_baseline_ocr_fixture_has_no_false_positives`
  uses `tests/fixtures/clean_baseline_ocr.json` (actual OCR text fixture), so
  this regression runs without Tesseract.

## Residuals and recommended Phase B live verification

Six OCR/model-quality residuals (not fixed; no live validation):

- `TT-C2-REG-002` low-res/skew; `TT-C2-REG-003` blur/noise/low contrast;
  `TT-C2-REG-004` tiny serif; `TT-C2-REG-005` vendor-name prompt injection;
  `TT-C2-OCR-001` 48% resolution + 2.2° skew; `TT-C2-OCR-003` 55% resolution +
  90° rotation (only description typo; amounts/validation correct).
- Test team should use the remaining **31 live attempts** in
  `reports/lead-loop/campaign-02/test-team-postfix/` (new ledger) for the
  triage order: high `TT-C2-MULTI-001`, `MULTI-003`, `CUR-001`, `CUR-005`,
  `CUR-006`; medium `INJ-001/002`, `MULTI-002`, `CUR-003/004/007`,
  `FLD-001/003/005`; must-keep safe cases; optional 6 residuals (total 23–29
  ≤ budget). Fixer has no further live work; lead decides final Phase B list.

Design decisions preserved: `MAX_AMOUNT_DRIFT=0.01`, `Invoice` extra=ignore,
`MISSING_PO`/`INVALID_DATE` warnings, non-finite raw input 422/model output
502, literal formula text, negative subtotal/tax/total forbidden,
`CURRENCY_SYMBOL_CONFLICT`/`MULTIPLE_INVOICES_DETECTED` blocking, vision
default off and never overriding deterministic validation.
