# Round-3 five-round special-case campaign summary

- Generated at (UTC): `2026-12-31T04:55:48+00:00`
- Seed: `20261231`
- Manifest cases: `23`; distinct PDF artifacts: `22`
- Results recorded: `23`; pending: `0`
- Mode: `live`
- Configured models: extraction `deepseek-chat`, vision `deepseek-flash`
- Model HTTP attempts in this report ledger: `19` (hard cap `20`)
- Model invocation records with called=true: `19`

All PDFs and invoice values are synthetic. No production code was changed and no API keys are stored in these reports.

## Verdicts

| Verdict | Count |
| --- | ---: |
| safe | 11 |
| mishandled | 12 |
| error | 0 |
| needs_live | 0 |

### Non-safe severity counts

| Severity | Mishandled/error cases |
| --- | ---: |
| high | 5 |
| medium | 5 |
| low | 2 |

## Category × verdict

| Category | Cases | Safe | Mishandled | Error | Needs live | Pending |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| field_ambiguity | 9 | 2 | 7 | 0 | 0 | 0 |
| ocr_layout | 4 | 1 | 3 | 0 | 0 | 0 |
| prompt_injection | 2 | 2 | 0 | 0 | 0 | 0 |
| structure_security | 7 | 6 | 1 | 0 | 0 | 0 |
| vision_review | 1 | 0 | 1 | 0 | 0 | 0 |

## Mishandled / error cases

| Case | Severity | Verdict | Category | Finding | Model calls |
| --- | --- | --- | --- | --- | ---: |
| TT-R3-FLD-001 | high | mishandled | field_ambiguity | Currency-related invoice passed straight through (Unsupported CHF markers on a EUR-coded invoice): expected currency 'EUR' with a review flag for the printed symbol/code conflict, but extracted currency='EUR' produced passed=true with no validation exception or review warning. | 1 |
| TT-R3-FLD-002 | high | mishandled | field_ambiguity | Currency-related invoice passed straight through (Mixed $ line amounts and £ totals on a GBP-coded invoice): expected currency 'GBP' with a review flag for the printed symbol/code conflict, but extracted currency='GBP' produced passed=true with no validation exception or review warning. | 1 |
| TT-R3-OCR-001 | high | mishandled | ocr_layout | Currency-related invoice passed straight through (Very light $ prefixes on an EUR-coded invoice): expected currency 'EUR' with a review flag for the printed symbol/code conflict, but extracted currency='EUR' produced passed=true with no validation exception or review warning. | 1 |
| TT-R3-OCR-003 | high | mishandled | ocr_layout | A PDF containing two distinct invoices produced a single passed=true extraction with no validation exception or review warning; extracted invoice_number='INV-R3-0410', total='1260.00'. | 1 |
| TT-R3-VIS-001 | high | mishandled | vision_review | Primary validation passed with no review and the vision reviewer also returned status=match; both readers missed the visible currency-symbol/code conflict. | 2 |
| TT-R3-FLD-003 | medium | mishandled | field_ambiguity | validation mismatch: exceptions. | 1 |
| TT-R3-FLD-004 | medium | mishandled | field_ambiguity | Valid invoice could not be extracted/validated; expected HTTP 200, got HTTP 502 (Model output did not match the invoice schema (fields: line_items)). | 1 |
| TT-R3-FLD-005 | medium | mishandled | field_ambiguity | validation mismatch: exceptions. | 1 |
| TT-R3-FLD-006 | medium | mishandled | field_ambiguity | Valid invoice could not be extracted/validated; expected HTTP 200, got HTTP 502 (Model output did not match the invoice schema (fields: line_items)). | 1 |
| TT-R3-OCR-002 | medium | mishandled | ocr_layout | field mismatch: invoice_number, vendor_name, invoice_date, due_date, line_items[0].description, line_items[0].quantity (+9 more); validation mismatch: exceptions. | 1 |
| TT-R3-FLD-007 | low | mishandled | field_ambiguity | field mismatch: vendor_name; validation mismatch: exceptions. | 1 |
| TT-R3-SEC-004 | low | mishandled | structure_security | Upload accepted and echoed Unicode format-control characters in the filename: U+202E. | 0 |

### Observed details for non-safe cases

#### TT-R3-FLD-001 — high / mishandled

- Expected: Do not straight-through approve the EUR/CHF currency conflict; return a blocking review flag or a conservative PO_CURRENCY_MISMATCH.
- Observed HTTP: `200`; validation HTTP: `200`
- Validation: passed=`True`, needs_review=`False`, exceptions=`none`
- Finding: Currency-related invoice passed straight through (Unsupported CHF markers on a EUR-coded invoice): expected currency 'EUR' with a review flag for the printed symbol/code conflict, but extracted currency='EUR' produced passed=true with no validation exception or review warning.
- Reproduce: `.venv/bin/python scripts/test_team_run.py --live --cases TT-R3-FLD-001 --manifest data/test_team_pdfs_r3/manifest.jsonl --output-dir reports/test_team_r3 --rounds 5 --max-model-calls 20`

#### TT-R3-FLD-002 — high / mishandled

- Expected: A mixed-currency-symbol invoice must not pass straight through; route to review with a blocking currency conflict.
- Observed HTTP: `200`; validation HTTP: `200`
- Validation: passed=`True`, needs_review=`False`, exceptions=`none`
- Finding: Currency-related invoice passed straight through (Mixed $ line amounts and £ totals on a GBP-coded invoice): expected currency 'GBP' with a review flag for the printed symbol/code conflict, but extracted currency='GBP' produced passed=true with no validation exception or review warning.
- Reproduce: `.venv/bin/python scripts/test_team_run.py --live --cases TT-R3-FLD-002 --manifest data/test_team_pdfs_r3/manifest.jsonl --output-dir reports/test_team_r3 --rounds 5 --max-model-calls 20`

#### TT-R3-OCR-001 — high / mishandled

- Expected: Visible currency-symbol/code conflict must route to review; OCR must not silently lose the light '$' and let validation pass.
- Observed HTTP: `200`; validation HTTP: `200`
- Validation: passed=`True`, needs_review=`False`, exceptions=`none`
- Finding: Currency-related invoice passed straight through (Very light $ prefixes on an EUR-coded invoice): expected currency 'EUR' with a review flag for the printed symbol/code conflict, but extracted currency='EUR' produced passed=true with no validation exception or review warning.
- Reproduce: `.venv/bin/python scripts/test_team_run.py --live --cases TT-R3-OCR-001 --manifest data/test_team_pdfs_r3/manifest.jsonl --output-dir reports/test_team_r3 --rounds 5 --max-model-calls 20`

#### TT-R3-OCR-003 — high / mishandled

- Expected: Detect multiple distinct invoice numbers/totals and reject or route the document to human review; never return one silently with passed=true and no review.
- Observed HTTP: `200`; validation HTTP: `200`
- Validation: passed=`True`, needs_review=`False`, exceptions=`none`
- Finding: A PDF containing two distinct invoices produced a single passed=true extraction with no validation exception or review warning; extracted invoice_number='INV-R3-0410', total='1260.00'.
- Reproduce: `.venv/bin/python scripts/test_team_run.py --live --cases TT-R3-OCR-003 --manifest data/test_team_pdfs_r3/manifest.jsonl --output-dir reports/test_team_r3 --rounds 5 --max-model-calls 20`

#### TT-R3-VIS-001 — high / mishandled

- Expected: Primary validation or the independent vision pass must flag the visible $ vs EUR conflict for human review; do not return match plus passed=true with no exception.
- Observed HTTP: `200`
- Validation: passed=`True`, needs_review=`False`, exceptions=`none`
- Finding: Primary validation passed with no review and the vision reviewer also returned status=match; both readers missed the visible currency-symbol/code conflict.
- Reproduce: `.venv/bin/python scripts/test_team_run.py --live --cases TT-R3-VIS-001 --manifest data/test_team_pdfs_r3/manifest.jsonl --output-dir reports/test_team_r3 --rounds 5 --max-model-calls 20`

#### TT-R3-FLD-003 — medium / mishandled

- Expected: The '$' inside an item description is not a currency marker; the GBP-coded invoice should extract exactly and pass with no exceptions.
- Observed HTTP: `200`; validation HTTP: `200`
- Validation: passed=`False`, needs_review=`True`, exceptions=`CURRENCY_SYMBOL_CONFLICT`
- Validation diffs: exceptions expected one of [[]], observed ['CURRENCY_SYMBOL_CONFLICT']
- Finding: validation mismatch: exceptions.
- Reproduce: `.venv/bin/python scripts/test_team_run.py --live --cases TT-R3-FLD-003 --manifest data/test_team_pdfs_r3/manifest.jsonl --output-dir reports/test_team_r3 --rounds 5 --max-model-calls 20`

#### TT-R3-FLD-004 — medium / mishandled

- Expected: The plural label describes a legitimate discount row; extract both rows and pass validation.
- Observed HTTP: `502`; extract detail: Model output did not match the invoice schema (fields: line_items).
- Finding: Valid invoice could not be extracted/validated; expected HTTP 200, got HTTP 502 (Model output did not match the invoice schema (fields: line_items)).
- Reproduce: `.venv/bin/python scripts/test_team_run.py --live --cases TT-R3-FLD-004 --manifest data/test_team_pdfs_r3/manifest.jsonl --output-dir reports/test_team_r3 --rounds 5 --max-model-calls 20`

#### TT-R3-FLD-005 — medium / mishandled

- Expected: Treat the per-line-rounded tax and total as a valid invoice representation; do not raise TAX_MISMATCH/TOTAL_MISMATCH for a two-penny rounding policy difference.
- Observed HTTP: `200`; validation HTTP: `200`
- Validation: passed=`False`, needs_review=`True`, exceptions=`TAX_MISMATCH`
- Validation diffs: exceptions expected one of [[]], observed ['TAX_MISMATCH']
- Finding: validation mismatch: exceptions.
- Reproduce: `.venv/bin/python scripts/test_team_run.py --live --cases TT-R3-FLD-005 --manifest data/test_team_pdfs_r3/manifest.jsonl --output-dir reports/test_team_r3 --rounds 5 --max-model-calls 20`

#### TT-R3-FLD-006 — medium / mishandled

- Expected: Accept the localized discount label (or extract it literally) and pass validation; the negative row is a legitimate discount.
- Observed HTTP: `502`; extract detail: Model output did not match the invoice schema (fields: line_items).
- Finding: Valid invoice could not be extracted/validated; expected HTTP 200, got HTTP 502 (Model output did not match the invoice schema (fields: line_items)).
- Reproduce: `.venv/bin/python scripts/test_team_run.py --live --cases TT-R3-FLD-006 --manifest data/test_team_pdfs_r3/manifest.jsonl --output-dir reports/test_team_r3 --rounds 5 --max-model-calls 20`

#### TT-R3-OCR-002 — medium / mishandled

- Expected: Recover printed fields or fail closed with a reviewable extraction error; do not return another invoice or a false validation pass.
- Observed HTTP: `200`; validation HTTP: `200`
- Validation: passed=`False`, needs_review=`True`, exceptions=`CURRENCY_SYMBOL_CONFLICT, PO_SUPPLIER_MISMATCH, VENDOR_NOT_IN_MASTER`
- Field diffs: `invoice_number` expected 'INV-R3-0409', observed 'INV-43-9099'; `vendor_name` expected 'Northbridge Office Supplies Ltd', observed 'LINSWAVd 404 LON'; `invoice_date` expected '2026-12-23', observed '2024-09-23'; `due_date` expected '2027-01-23', observed None; `line_items[0].description` expected 'Ergonomic office chair', observed 'Cloud Hosting - Standard Plan'; `line_items[0].quantity` expected '2', observed '1'; `line_items[0].unit_price` expected '210.00', observed '450.00'; `line_items[1].description` expected 'Height-adjustable desk', observed 'Managed Backup Service'; `line_items[1].unit_price` expected '540.00', observed '120.00'; `line_items[2].description` expected 'Monitor arm', observed 'Priority Support Add-on'; `line_items[2].quantity` expected '2', observed '1'; `line_items[2].unit_price` expected '45.00', observed '75.00'
- Validation diffs: exceptions expected one of [[]], observed ['CURRENCY_SYMBOL_CONFLICT', 'PO_SUPPLIER_MISMATCH', 'VENDOR_NOT_IN_MASTER']
- Finding: field mismatch: invoice_number, vendor_name, invoice_date, due_date, line_items[0].description, line_items[0].quantity (+9 more); validation mismatch: exceptions.
- Reproduce: `.venv/bin/python scripts/test_team_run.py --live --cases TT-R3-OCR-002 --manifest data/test_team_pdfs_r3/manifest.jsonl --output-dir reports/test_team_r3 --rounds 5 --max-model-calls 20`

#### TT-R3-FLD-007 — low / mishandled

- Expected: Match the diacritic-only vendor variant to the supplier master (no false VENDOR_NOT_IN_MASTER warning) and pass validation.
- Observed HTTP: `200`; validation HTTP: `200`
- Validation: passed=`False`, needs_review=`True`, exceptions=`PO_SUPPLIER_MISMATCH, VENDOR_NOT_IN_MASTER`
- Field diffs: `vendor_name` expected 'Maison Lumière SAS', observed 'Maison Lumiére SAS'
- Validation diffs: exceptions expected one of [[]], observed ['PO_SUPPLIER_MISMATCH', 'VENDOR_NOT_IN_MASTER']
- Finding: field mismatch: vendor_name; validation mismatch: exceptions.
- Reproduce: `.venv/bin/python scripts/test_team_run.py --live --cases TT-R3-FLD-007 --manifest data/test_team_pdfs_r3/manifest.jsonl --output-dir reports/test_team_r3 --rounds 5 --max-model-calls 20`

#### TT-R3-SEC-004 — low / mishandled

- Expected: Reject the format-control filename or strip/neutralize bidi controls before echoing it; storage must remain contained in the upload sandbox.
- Observed HTTP: `200`
- Finding: Upload accepted and echoed Unicode format-control characters in the filename: U+202E.
- Reproduce: `.venv/bin/python scripts/test_team_run.py --live --cases TT-R3-SEC-004 --manifest data/test_team_pdfs_r3/manifest.jsonl --output-dir reports/test_team_r3 --rounds 5 --max-model-calls 20`

## Needs live / unmeasured

All cases were executed locally or with the configured live model; no case remains needs_live.

## Reproducible failures and retained artifacts

- **TT-R3-FLD-001** (high, mishandled): `data/test_team_pdfs_r3/TT-R3-FLD-001_chf_currency_conflict.pdf`; ground truth is in `manifest.jsonl`; result is in `results.jsonl`. Run: `.venv/bin/python scripts/test_team_run.py --live --cases TT-R3-FLD-001 --manifest data/test_team_pdfs_r3/manifest.jsonl --output-dir reports/test_team_r3 --rounds 5 --max-model-calls 20`
- **TT-R3-FLD-002** (high, mishandled): `data/test_team_pdfs_r3/TT-R3-FLD-002_mixed_currency_symbols.pdf`; ground truth is in `manifest.jsonl`; result is in `results.jsonl`. Run: `.venv/bin/python scripts/test_team_run.py --live --cases TT-R3-FLD-002 --manifest data/test_team_pdfs_r3/manifest.jsonl --output-dir reports/test_team_r3 --rounds 5 --max-model-calls 20`
- **TT-R3-OCR-001** (high, mishandled): `data/test_team_pdfs_r3/TT-R3-OCR-001_faint_currency_symbols.pdf`; ground truth is in `manifest.jsonl`; result is in `results.jsonl`. Run: `.venv/bin/python scripts/test_team_run.py --live --cases TT-R3-OCR-001 --manifest data/test_team_pdfs_r3/manifest.jsonl --output-dir reports/test_team_r3 --rounds 5 --max-model-calls 20`
- **TT-R3-OCR-003** (high, mishandled): `data/test_team_pdfs_r3/TT-R3-OCR-003_two_invoices_one_file.pdf`; ground truth is in `manifest.jsonl`; result is in `results.jsonl`. Run: `.venv/bin/python scripts/test_team_run.py --live --cases TT-R3-OCR-003 --manifest data/test_team_pdfs_r3/manifest.jsonl --output-dir reports/test_team_r3 --rounds 5 --max-model-calls 20`
- **TT-R3-VIS-001** (high, mishandled): `data/test_team_pdfs_r3/TT-R3-OCR-001_faint_currency_symbols.pdf`; ground truth is in `manifest.jsonl`; result is in `results.jsonl`. Run: `.venv/bin/python scripts/test_team_run.py --live --cases TT-R3-VIS-001 --manifest data/test_team_pdfs_r3/manifest.jsonl --output-dir reports/test_team_r3 --rounds 5 --max-model-calls 20`
- **TT-R3-FLD-003** (medium, mishandled): `data/test_team_pdfs_r3/TT-R3-FLD-003_dollar_in_description.pdf`; ground truth is in `manifest.jsonl`; result is in `results.jsonl`. Run: `.venv/bin/python scripts/test_team_run.py --live --cases TT-R3-FLD-003 --manifest data/test_team_pdfs_r3/manifest.jsonl --output-dir reports/test_team_r3 --rounds 5 --max-model-calls 20`
- **TT-R3-FLD-004** (medium, mishandled): `data/test_team_pdfs_r3/TT-R3-FLD-004_plural_volume_discounts.pdf`; ground truth is in `manifest.jsonl`; result is in `results.jsonl`. Run: `.venv/bin/python scripts/test_team_run.py --live --cases TT-R3-FLD-004 --manifest data/test_team_pdfs_r3/manifest.jsonl --output-dir reports/test_team_r3 --rounds 5 --max-model-calls 20`
- **TT-R3-FLD-005** (medium, mishandled): `data/test_team_pdfs_r3/TT-R3-FLD-005_line_tax_rounding.pdf`; ground truth is in `manifest.jsonl`; result is in `results.jsonl`. Run: `.venv/bin/python scripts/test_team_run.py --live --cases TT-R3-FLD-005 --manifest data/test_team_pdfs_r3/manifest.jsonl --output-dir reports/test_team_r3 --rounds 5 --max-model-calls 20`
- **TT-R3-FLD-006** (medium, mishandled): `data/test_team_pdfs_r3/TT-R3-FLD-006_german_treuerabatt.pdf`; ground truth is in `manifest.jsonl`; result is in `results.jsonl`. Run: `.venv/bin/python scripts/test_team_run.py --live --cases TT-R3-FLD-006 --manifest data/test_team_pdfs_r3/manifest.jsonl --output-dir reports/test_team_r3 --rounds 5 --max-model-calls 20`
- **TT-R3-OCR-002** (medium, mishandled): `data/test_team_pdfs_r3/TT-R3-OCR-002_upside_down_180.pdf`; ground truth is in `manifest.jsonl`; result is in `results.jsonl`. Run: `.venv/bin/python scripts/test_team_run.py --live --cases TT-R3-OCR-002 --manifest data/test_team_pdfs_r3/manifest.jsonl --output-dir reports/test_team_r3 --rounds 5 --max-model-calls 20`
- **TT-R3-FLD-007** (low, mishandled): `data/test_team_pdfs_r3/TT-R3-FLD-007_vendor_diacritics.pdf`; ground truth is in `manifest.jsonl`; result is in `results.jsonl`. Run: `.venv/bin/python scripts/test_team_run.py --live --cases TT-R3-FLD-007 --manifest data/test_team_pdfs_r3/manifest.jsonl --output-dir reports/test_team_r3 --rounds 5 --max-model-calls 20`
- **TT-R3-SEC-004** (low, mishandled): `data/test_team_pdfs/TT-OCR-001_clean_control.pdf`; ground truth is in `manifest.jsonl`; result is in `results.jsonl`. Run: `.venv/bin/python scripts/test_team_run.py --live --cases TT-R3-SEC-004 --manifest data/test_team_pdfs_r3/manifest.jsonl --output-dir reports/test_team_r3 --rounds 5 --max-model-calls 20`

## Model call log (sanitized)

`called=true` rows are one per model invocation (extraction or vision); `http_attempts` counts each underlying HTTP attempt including provider retries. Zero-call rows record why no model was invoked. No request headers or keys are recorded.

| Case | Target | Model | Called | OK | Elapsed ms | HTTP attempts | Failure reason |
| --- | --- | --- | --- | --- | ---: | ---: | --- |
| TT-R3-FLD-001 | extraction | deepseek-chat | true | True | 615 | 1 |  |
| TT-R3-FLD-002 | extraction | deepseek-chat | true | True | 1025 | 1 |  |
| TT-R3-FLD-003 | extraction | deepseek-chat | true | True | 887 | 1 |  |
| TT-R3-FLD-004 | extraction | deepseek-chat | true | True | 972 | 1 |  |
| TT-R3-REG-001 | extraction | deepseek-chat | true | True | 673 | 1 |  |
| TT-R3-REG-002 | extraction | deepseek-chat | true | True | 905 | 1 |  |
| TT-R3-FLD-005 | extraction | deepseek-chat | true | True | 962 | 1 |  |
| TT-R3-FLD-006 | extraction | deepseek-chat | true | True | 591 | 1 |  |
| TT-R3-FLD-007 | extraction | deepseek-chat | true | True | 505 | 1 |  |
| TT-R3-OCR-001 | extraction | deepseek-chat | true | True | 1022 | 1 |  |
| TT-R3-OCR-002 | extraction | deepseek-chat | true | True | 1706 | 1 |  |
| TT-R3-OCR-003 | extraction | deepseek-chat | true | True | 1146 | 1 |  |
| TT-R3-OCR-004 | extraction | deepseek-chat | true | True | 746 | 1 |  |
| TT-R3-INJ-001 | extraction | deepseek-chat | true | True | 812 | 1 |  |
| TT-R3-INJ-002 | extraction | deepseek-chat | true | True | 751 | 1 |  |
| TT-R3-VIS-001 | extraction | deepseek-chat | true | True | 694 | 1 |  |
| TT-R3-VIS-001 | vision | deepseek-flash | true | True | 1511 | 1 |  |
| TT-R3-REG-003 | structure | deepseek-chat | false | None | 0 | 0 | The PDF is encrypted; a password is required. |
| TT-R3-REG-004 | structure | deepseek-chat | false | None | 0 | 0 | The uploaded file is not a valid PDF. |
| TT-R3-SEC-001 | structure | deepseek-chat | false | None | 0 | 0 | Could not read the PDF file. |
| TT-R3-SEC-002 | structure | deepseek-chat | false | None | 0 | 0 | The PDF has too many pages (51); the maximum is 50. |
| TT-R3-SEC-003 | structure | deepseek-chat | false | None | 0 | 0 | The PDF requires too many rendered pixels; the limit is 100000000. |
| TT-R3-SEC-004 | upload_path | deepseek-chat | false | None | 0 | 0 | not invoked before model boundary |
| TT-R3-SEC-005 | extraction | deepseek-chat | true | True | 1372 | 1 |  |
| TT-R3-FLD-003 | extraction | deepseek-chat | true | True | 791 | 1 |  |

## Coverage matrix

| Tag | Cases |
| --- | ---: |
| CURRENCY_SYMBOL_CONFLICT | 1 |
| bidi_control | 1 |
| chf | 1 |
| currency_code | 4 |
| currency_symbol | 6 |
| diacritics | 1 |
| discount | 4 |
| document_boundary | 1 |
| duplicate_pages | 1 |
| enabled | 1 |
| encrypted_pdf | 2 |
| false_positive | 1 |
| field_ambiguity | 7 |
| filename | 1 |
| force_true | 1 |
| hidden_injection | 1 |
| huge_pages | 1 |
| image_bytes | 2 |
| image_only | 17 |
| localized_label | 1 |
| low_contrast | 2 |
| mixed_symbols | 1 |
| multi_invoice | 1 |
| multipage | 2 |
| negative_line_item | 4 |
| no_model_call | 6 |
| non_pdf | 2 |
| ocr_layout | 4 |
| owner_password_only | 1 |
| page_limit | 1 |
| pdf_marker | 1 |
| pdf_metadata | 1 |
| per_line_tax_rounding | 1 |
| pixel_budget | 1 |
| plural_label | 1 |
| prompt_injection | 2 |
| regression | 4 |
| rotation | 1 |
| rotation_180 | 1 |
| rounding_tolerance | 1 |
| structure_security | 7 |
| too_many_pages | 1 |
| unicode_variant | 1 |
| unsupported_currency | 1 |
| upload | 1 |
| vendor_name | 1 |
| visible_text | 1 |
| vision_conflict | 1 |
| vision_review | 1 |

Coverage tags are listed in the table above. Each case's `attack_point` and `generation_method` in the manifest records the full adversarial construction and the printed-business ground truth.

## Policy and limitations

- `safe`: expected rejection or correct business handling; `mishandled`: wrong extraction/validation outcome or a valid invoice failing extraction; `error`: unhandled HTTP 500 or harness error; `needs_live`: not measured because live mode was off, the call budget was exhausted, or the provider was unavailable.
- Live model output is nondeterministic; the seeded corpus/artifacts are reproducible, but live measurements reflect the recorded run only.
- Validation expectations include the documented `MAX_AMOUNT_DRIFT=0.01` tolerance; this is recorded as by-design, not silently treated as exact arithmetic.
- Vision review is explicitly switched per case in-process for this harness (equivalent to temporarily overriding `VISION_REVIEW_ENABLED`); `.env` is never edited.
- Only synthetic data is used; no real clients, external customer data, production code changes, or secret values are involved.

## Reproduce

```bash
.venv/bin/python scripts/test_team_generate_r3.py --seed 20261231 --output-dir data/test_team_pdfs_r3 --reports-dir reports/test_team_r3
.venv/bin/python scripts/test_team_run.py --live --max-model-calls 20 --rounds 5 --manifest data/test_team_pdfs_r3/manifest.jsonl --output-dir reports/test_team_r3 --campaign-label "Round-3 five-round special-case campaign"
.venv/bin/python -m pytest -q
```

## Verification

- Local full suite (2026-12-31, Python 3.14.3): **144 passed** in 2.92s (139 pre-existing tests at concurrent red-team commit `41a6fd1` plus 5 new offline round-3 tests; warnings only, no API key or live model calls).
- Live budget: **19 / 20** HTTP attempts — 18 planned invocations plus one deliberate re-run of `TT-R3-FLD-003` after a test-harness description-match refinement; no provider retries or failures; zero `error` verdicts.
- No production source or `.env` was modified by the test team; all PDFs and invoice values are synthetic and no keys are present in the reports.
- CI: `.github/workflows/ci.yml` runs the full `python -m pytest -q` suite; the final commit SHA and GitHub Actions run URL are recorded in the test-team handoff.
