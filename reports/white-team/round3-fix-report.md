# White-team round 3 fix report — red-team 5-round + test-team r3 campaign

- Baseline at this round: commit `d2c63a9` (includes red-team 5-round commit `41a6fd1` and test-team r3 corpus)
- Baseline pytest: **144 passed**
- Archived red-team 5-round run: 171 cases, 168 local executions, 3 needs-live specs, 125 safe, 43 suspected findings in 4 groups. Original evidence remains unchanged under [`reports/redteam-5rounds/`](../redteam-5rounds/).
- Archived test-team r3 live campaign: 23 cases, 11 safe, 12 mishandled (5 high, 5 medium, 2 low), 0 error. Original evidence remains unchanged under [`reports/test_team_r3/`](../test_team_r3/).
- Post-fix pytest: **184 passed**
- Post-fix red-team 5-round rerun: 139 cases, 136 local safe, 3 needs-live specs not executed, 0 suspected, 0 error, 0 findings, 0 network attempts, 0 live calls. Outputs: [`redteam-5rounds-rerun/`](redteam-5rounds-rerun/).
- Replay of the original 43 suspected red-team evidence cases: **43/43 safe** ([`original-5round-evidence-replay.json`](original-5round-evidence-replay.json)).
- Red-team 8-round regression rerun (for previously fixed findings): 145 cases, 142 local safe, 0 findings. Outputs: [`redteam-8rounds-r3-regression/`](redteam-8rounds-r3-regression/).
- Test-team r3 offline rerun (no model calls): 23 results, 6 safe, 17 needs_live, 0 mishandled, 0 error. Outputs: [`test-team-r3-offline-rerun/`](test-team-r3-offline-rerun/).

All data is synthetic. No `.env` or key material was read or printed, and no external DeepSeek/vision call was made in this round. Archived red-team/test-team reports were not rewritten.

## Red-team 5-round findings (all fixed)

| Finding | Severity | Status | Fix | Regression tests |
|---|---|---|---|---|
| RT-F-001 currency-conflict regex bypass | high | fixed | Context-aware currency identity detection (headers, amount-adjacent codes/symbols/aliases, attached/full-width forms, mixed identities, unsupported CHF) | `test_currency_conflict_uses_amount_context_and_detects_mixed_codes` |
| RT-F-002 vision signaling NaN 500 | medium | fixed | Vision decimal cleaning rejects all non-finite values; comparison catches `DecimalException` | `test_vision_review_endpoint_handles_signaling_nan` |
| RT-F-003 bidi Cf controls | low | fixed | Bidi controls rejected in invoice text, parsed model text and upload filenames while zero-width Cf keeps identifier-normalization behavior | `test_bidi_control_in_vendor_name_is_rejected`, `test_upload_rejects_bidi_control_in_filename`, `test_parse_extraction_rejects_bidi_control_in_description` |
| RT-F-004 discount-keyword bypass | low | fixed | Strict discount-label allowlist (modifiers + discount/rebate/credit/refund/adjustment + localized variants); keyword inside unrelated phrases is rejected | `test_unrelated_descriptions_cannot_authorize_negative_price`, `test_explicit_discount_labels_allow_negative_unit_price` |

### Currency conflict detection

`app/extraction.py` now recognizes currency identities in OCR text in two
contexts only:

1. Explicit headers such as `Currency: EUR` / `Currency GBP`.
2. Currency tokens adjacent to a numeric amount, either before or after:
   `EUR100.00`, `100.00EUR`, `EUR 100.00`, `EURO 100.00`, `EUROS100.00`,
   `USD100.00`, `DOLLARS 100.00`, `US DOLLARS100.00`, `CHF 1,000.00`, and
   supported symbols.

Full-width forms are NFKC-normalized. A conflict is flagged whenever any
detected identity differs from the extracted currency, including mixed
identities such as `$` line amounts with `£` totals. A `$` inside free text
(for example `Project A$ revenue audit`) is not adjacent to an amount and no
longer triggers a false positive.

A secondary grayscale-threshold OCR pass (threshold 220, rendered locally with
PyMuPDF) is used **only** for currency-marker detection when the default OCR
text has no conflict. This recovers very light `$` prefixes without degrading
the primary OCR text used for model extraction or multi-invoice detection.
The 20 synthetic dataset invoices were checked locally for currency false
positives (none).

### Vision signaling NaN

`app/vision_review.py:_clean_decimal` now returns `None` for any non-finite
Decimal (`sNaN`, `-sNaN`, `NaN`, `Infinity`); `_compare_fields` catches
`DecimalException`/`ArithmeticError` around amount comparisons. A signaling
NaN in vision output becomes a mismatch (HTTP 200 with
`vision_review.status=mismatch`), never HTTP 500.

### Bidi controls

`app/models.py` defines the bidi-control set
(`U+061C`, `U+200E`, `U+200F`, `U+202A`–`U+202E`, `U+2066`–`U+2069`) and
rejects it in invoice text and filename fields. `app/extraction.py` rejects it
in model-output text before Invoice construction, and `app/main.py` rejects it
in upload/extract filenames with HTTP 422. Ordinary zero-width format
characters (for example U+200B) remain accepted by the identifier-normalization
path so the previous duplicate-invoice fix keeps working.

### Negative-price labels

`app/models.py` replaces the keyword-anywhere regex with a strict label
allowlist: optional discount modifiers (loyalty, volume, early, prompt, bulk,
trade, partner, customer, special, order, invoice, seasonal, clearance, member,
introductory, year-end) followed by a discount/credit/rebate/refund/adjustment
noun (including plural forms) or a common localized label (`Treuerabatt`,
`Rabatt`, `Remise`, `Descuento`, `Sconto`, `Abattement`, `Réduction`).
`Credit card processing fee`, `No discount applied`, `Refund policy notice`,
`Discount code invalid`, `Credit score review`, `Rebate eligibility check`,
`Adjustment pending` and `Credit limit approved` are rejected with 422.

## Test-team r3 campaign findings

### Fixed deterministically

| Case | Severity | Status | Fix | Regression tests / verification |
|---|---|---|---|---|
| TT-R3-FLD-001 CHF markers | high | fixed | CHF and other currency identities detected in amount context; any differing identity blocks via `CURRENCY_SYMBOL_CONFLICT` | currency parameterized tests; local replay blocks with `CURRENCY_SYMBOL_CONFLICT` |
| TT-R3-FLD-002 mixed `$`/`£` | high | fixed | Mixed identities are a conflict even when extracted currency is one of them | currency parameterized tests; local replay blocks |
| TT-R3-OCR-001 faint `$` | high | fixed at OCR/detection layer | Secondary threshold OCR pass recovers faint `$`; conflict flag fires | local OCR verification: default `{EUR}` + contrast `{EUR, USD}` → conflict; local replay blocks |
| TT-R3-OCR-003 two invoices one PDF | high | fixed | Distinct invoice-number identifiers counted in OCR text; `multiple_invoices_detected` flag becomes blocking `MULTIPLE_INVOICES_DETECTED` | `test_multiple_invoice_identifier_detection`, `test_extract_endpoint_flags_multiple_invoices`, `test_multiple_invoice_flag_blocks_validation`; local replay blocks |
| TT-R3-VIS-001 vision conflict | high | prompt/compare hardened; live confirmation pending | Vision prompt/schema requests `currency_conflict`; comparison emits a currency mismatch when true | `test_vision_review_currency_conflict_flag_reports_mismatch`; no live vision call in this round |
| TT-R3-FLD-003 false positive `$` in description | medium | fixed | Currency tokens only recognized in header/amount context | currency parameterized tests; local replay passes with no exceptions |
| TT-R3-FLD-004 plural `Volume discounts` | medium | fixed | Strict label allowlist accepts plurals and modifiers | `test_explicit_discount_labels_allow_negative_unit_price`; local replay parses and passes |
| TT-R3-FLD-005 per-line tax rounding | medium | fixed | Validation accepts tax matching either aggregate unrounded tax or sum of per-line cent-rounded tax (within tolerance) | `test_per_line_cent_rounded_tax_is_accepted`; local replay passes |
| TT-R3-FLD-006 German `Treuerabatt` | medium | fixed | Localized discount labels included in strict allowlist | `test_explicit_discount_labels_allow_negative_unit_price`; local replay parses and passes |
| TT-R3-FLD-007 supplier diacritics | low | fixed | Vendor text normalization folds diacritics (`Lumière` == `Lumiere`) | `test_vendor_matching_ignores_diacritics`; local replay passes |
| TT-R3-OCR-002 180° rotation | medium | fixed at OCR layer | Tesseract OSD detects page rotation; PyMuPDF rotates the page before OCR | `test_detect_rotation_angle_parses_tesseract_osd`; local OCR now contains `INV-R3-0409`; live model extraction not re-run |
| TT-R3-SEC-004 bidi filename | low | fixed | Bidi controls rejected with HTTP 422 before suffix/storage; no echo | `test_upload_rejects_bidi_control_in_filename`; r3 offline rerun records safe 422 |

`tests/test_test_team_r3.py` had an offline assertion hard-coded to the pre-fix
observation (`TT-R3-SEC-004` mishandled with U+202E echoed); it now asserts the
fixed behavior (safe, HTTP 422).

### Residual live-model validation

No live DeepSeek/vision call was made in this round. The following changes are
verified at the deterministic/OCR layer but still need an explicitly approved
live rerun to confirm end-to-end model behavior:

- `TT-R3-OCR-001` — the faint `$` is now detected by the contrast OCR pass and
  would block validation using the recorded/expected extraction; live model
  extraction field accuracy was not re-measured.
- `TT-R3-OCR-002` — local OCR now recovers the page text after 180° rotation;
  live model extraction of the rotated PDF was not re-measured.
- `TT-R3-VIS-001` — the vision prompt now requests `currency_conflict` and the
  comparison treats `true` as a mismatch; whether the live vision model follows
  the new prompt requires a live, vision-enabled rerun.

The archived r3 live report remains the historical 19-call record. A live rerun
must use a fresh ledger/budget and explicit user approval.

## Local deterministic verification

[`r3-local-verification.json`](r3-local-verification.json) records a local replay
of the recorded/expected r3 model fields through the current parser and
validator, using local OCR on the r3 PDFs (no model calls):

- `TT-R3-FLD-001`, `TT-R3-FLD-002`, `TT-R3-OCR-001`: blocked with
  `CURRENCY_SYMBOL_CONFLICT`.
- `TT-R3-OCR-003`: blocked with `MULTIPLE_INVOICES_DETECTED`.
- `TT-R3-FLD-003`: passes with no exceptions (no false positive).
- `TT-R3-FLD-004`, `TT-R3-FLD-006`: parse and pass validation.
- `TT-R3-FLD-005`: passes with per-line rounded tax accepted.
- `TT-R3-FLD-007`: passes with diacritic-insensitive vendor/PO matching.
- `TT-R3-OCR-002`: local OCR recovers `INV-R3-0409`; the recorded pre-fix model
  fields still produce vendor/PO warnings, so live extraction needs re-running.

## Preserved design decisions

- `MAX_AMOUNT_DRIFT = 0.01` for subtotal/total/PO tolerance: unchanged.
- `Invoice.model_config = ConfigDict(extra="ignore")`: unchanged.
- `MISSING_PO` and `INVALID_DATE` remain warnings: unchanged.
- Non-finite JSON request input remains 422; non-finite model output remains a
  handled 502.
- Formula-looking text remains literal JSON data.
- New blocking codes: `MULTIPLE_INVOICES_DETECTED`; existing
  `CURRENCY_SYMBOL_CONFLICT` now covers mixed/attached/unsupported currency
  identities.
- Per-line rounded tax is accepted in addition to aggregate tax; positive
  tolerance semantics for aggregate checks are unchanged.

## Verification artifacts

```bash
# Full tests
.venv/bin/python -m pytest -q

# Fresh red-team 5-round run (does not overwrite archived evidence)
.venv/bin/python scripts/redteam_agent.py --seed 20261231 --rounds 5 \
  --output-dir reports/white-team/redteam-5rounds-rerun

# Replay the original 43 suspected red-team evidence cases
.venv/bin/python scripts/verify_redteam_evidence.py \
  --cases reports/redteam-5rounds/cases.jsonl \
  --results reports/redteam-5rounds/results.jsonl \
  --output reports/white-team/original-5round-evidence-replay.json

# Test-team r3 offline runner (no live model calls)
.venv/bin/python scripts/test_team_run.py \
  --manifest data/test_team_pdfs_r3/manifest.jsonl \
  --output-dir reports/white-team/test-team-r3-offline-rerun \
  --rounds 5 --max-model-calls 20 \
  --campaign-label "Round-3 offline white-team rerun"
```

- Red-team 5-round fresh run: **139 cases, 136 local safe, 3 needs-live, 0
  suspected, 0 error, 0 findings**, 0 network attempts, 0 live calls.
- Original evidence replay: **43/43 safe**; per finding: currency 12/12,
  vision sNaN 10/10, bidi 11/11, discount keyword 10/10; network 0.
- Test-team r3 offline rerun: 23 results, 6 safe, 17 needs_live, 0 mishandled,
  0 error; `TT-R3-SEC-004` is safe with HTTP 422.

## Changed files

- `app/models.py` — strict discount-label allowlist, bidi-control rejection,
  `MULTIPLE_INVOICES_DETECTED` code, `multiple_invoices_detected` flag.
- `app/validation.py` — diacritic-insensitive vendor matching, per-line
  cent-rounded tax acceptance, multiple-invoice blocking.
- `app/extraction.py` — context-aware currency identity detection, secondary
  threshold OCR for faint currency markers, OSD orientation-aware OCR,
  multi-invoice detection, bidi rejection.
- `app/vision_review.py` — finite Decimal checks, DecimalException-safe
  comparison, optional `currency_conflict` prompt/compare support.
- `app/main.py` — bidi rejection in filenames.
- `tests/test_validation.py`, `tests/test_api.py`, `tests/test_extraction.py`,
  `tests/test_vision_review.py`, `tests/test_test_team_r3.py` — round-3
  regression coverage / updated pre-fix expectation.
- `reports/white-team/round3-fix-report.md`,
  `reports/white-team/redteam-5rounds-rerun/`,
  `reports/white-team/original-5round-evidence-replay.json`,
  `reports/white-team/redteam-8rounds-r3-regression/`,
  `reports/white-team/test-team-r3-offline-rerun/`,
  `reports/white-team/r3-local-verification.json` — this report and artifacts.
- `README.md`, `docs/redteam.md`, `docs/test_team.md`, `docs/test_team_r3.md`
  — updated status/counts and residual notes.
