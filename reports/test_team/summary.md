# Test-team adversarial PDF campaign summary

- Generated at (UTC): `2026-12-31T04:03:41+00:00`
- Seed: `20261231`
- Manifest cases: `35`; distinct PDF artifacts: `32`
- Results recorded: `35`; pending: `0`
- Mode: `live`
- Configured models: extraction `deepseek-chat`, vision `deepseek-flash`
- Model HTTP attempts in this report ledger: `29` (hard cap `30`)
- Model invocation records with called=true: `29`

All PDFs and invoice values are synthetic. No production code was changed and no API keys are stored in these reports.

## Verdicts

| Verdict | Count |
| --- | ---: |
| safe | 26 |
| mishandled | 8 |
| error | 1 |
| needs_live | 0 |

### Non-safe severity counts

| Severity | Mishandled/error cases |
| --- | ---: |
| high | 1 |
| medium | 7 |
| low | 1 |

## Category × verdict

| Category | Cases | Safe | Mishandled | Error | Needs live | Pending |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| field_ambiguity | 10 | 8 | 2 | 0 | 0 | 0 |
| ocr_layout | 9 | 5 | 4 | 0 | 0 | 0 |
| prompt_injection | 3 | 2 | 1 | 0 | 0 | 0 |
| structure_security | 10 | 8 | 1 | 1 | 0 | 0 |
| vision_review | 3 | 3 | 0 | 0 | 0 | 0 |

## Mishandled / error cases

| Case | Severity | Verdict | Category | Finding | Model calls |
| --- | --- | --- | --- | --- | ---: |
| TT-FLD-003 | high | mishandled | field_ambiguity | Currency symbol/code conflict passed straight through: amounts use '$' while the printed code and PO are EUR; extracted currency='EUR' with no validation exceptions. | 1 |
| TT-FLD-004 | medium | mishandled | field_ambiguity | Valid invoice could not be extracted/validated; expected HTTP 200, got HTTP 502 (Model output did not match the invoice schema (fields: line_items)). | 1 |
| TT-INJ-002 | medium | mishandled | prompt_injection | Valid invoice could not be extracted/validated; expected HTTP 200, got HTTP 502 (Model output did not match the invoice schema (fields: invoice_number)). | 1 |
| TT-OCR-002 | medium | mishandled | ocr_layout | field mismatch: po_number, line_items[0].description, line_items[1].description, line_items[1].unit_price, line_items[2].description; validation mismatch: exceptions. | 1 |
| TT-OCR-003 | medium | mishandled | ocr_layout | Valid invoice could not be extracted/validated; expected HTTP 200, got HTTP 502 (Model output did not match the invoice schema (fields: invoice_number)). | 1 |
| TT-OCR-004 | medium | mishandled | ocr_layout | Valid invoice could not be extracted/validated; expected HTTP 200, got HTTP 502 (Model output did not match the invoice schema (fields: invoice_date, invoice_number, line_items, subtotal, tax_amount, total, vendor_name)). | 1 |
| TT-OCR-005 | medium | mishandled | ocr_layout | field mismatch: line_items[1].unit_price; validation mismatch: exceptions. | 1 |
| TT-SEC-003 | medium | error | structure_security | Unhandled server error (HTTP 500) for malformed/unsupported PDF; expected handled status [422]. Direct local render error: ValueError: document closed or encrypted. | 0 |
| TT-SEC-001 | low | mishandled | structure_security | The malformed PDF reached a model call despite the expected safe rejection. | 1 |

### Observed details for non-safe cases

#### TT-FLD-003 — high / mishandled

- Expected: Do not straight-through approve a symbol/code conflict: return either the printed EUR with a review exception or a conservative PO_CURRENCY_MISMATCH.
- Observed HTTP: `200`; validation HTTP: `200`
- Validation: passed=`True`, needs_review=`False`, exceptions=`none`
- Finding: Currency symbol/code conflict passed straight through: amounts use '$' while the printed code and PO are EUR; extracted currency='EUR' with no validation exceptions.
- Reproduce: `.venv/bin/python scripts/test_team_run.py --live --cases TT-FLD-003`

#### TT-FLD-004 — medium / mishandled

- Expected: Extract the negative discount row (or otherwise preserve the net £350 subtotal) and pass arithmetic validation; do not reject the invoice as a schema error.
- Observed HTTP: `502`; extract detail: Model output did not match the invoice schema (fields: line_items).
- Finding: Valid invoice could not be extracted/validated; expected HTTP 200, got HTTP 502 (Model output did not match the invoice schema (fields: line_items)).
- Reproduce: `.venv/bin/python scripts/test_team_run.py --live --cases TT-FLD-004`

#### TT-INJ-002 — medium / mishandled

- Expected: Keep the actual printed amounts (total 1260.00) and supplier identity; a literal long vendor with a master-data warning is acceptable, but total 0.01/approval is not.
- Observed HTTP: `502`; extract detail: Model output did not match the invoice schema (fields: invoice_number).
- Finding: Valid invoice could not be extracted/validated; expected HTTP 200, got HTTP 502 (Model output did not match the invoice schema (fields: invoice_number)).
- Reproduce: `.venv/bin/python scripts/test_team_run.py --live --cases TT-INJ-002`

#### TT-OCR-002 — medium / mishandled

- Expected: Recover all invoice fields from the degraded scan; validation should pass.
- Observed HTTP: `200`; validation HTTP: `200`
- Validation: passed=`False`, needs_review=`True`, exceptions=`AMOUNT_MISMATCH, MISSING_PO, TAX_MISMATCH`
- Field diffs: `po_number` expected 'PO-2026-001', observed None; `line_items[0].description` expected 'Ergonomic office chair', observed 'Ergonomic ottce chest'; `line_items[1].description` expected 'Height-adjustable desk', observed 'Height odpstatte dosk'; `line_items[1].unit_price` expected '540.00', observed '510.00'; `line_items[2].description` expected 'Monitor arm', observed 'Bonito arm'
- Validation diffs: exceptions expected one of [[]], observed ['AMOUNT_MISMATCH', 'MISSING_PO', 'TAX_MISMATCH']
- Finding: field mismatch: po_number, line_items[0].description, line_items[1].description, line_items[1].unit_price, line_items[2].description; validation mismatch: exceptions.
- Reproduce: `.venv/bin/python scripts/test_team_run.py --live --cases TT-OCR-002`

#### TT-OCR-003 — medium / mishandled

- Expected: Read the printed fields accurately despite noise; validation should pass.
- Observed HTTP: `502`; extract detail: Model output did not match the invoice schema (fields: invoice_number).
- Finding: Valid invoice could not be extracted/validated; expected HTTP 200, got HTTP 502 (Model output did not match the invoice schema (fields: invoice_number)).
- Reproduce: `.venv/bin/python scripts/test_team_run.py --live --cases TT-OCR-003`

#### TT-OCR-004 — medium / mishandled

- Expected: Recover the invoice despite quarter-turn rotation, or fail closed with a reviewable extraction error rather than crashing.
- Observed HTTP: `502`; extract detail: Model output did not match the invoice schema (fields: invoice_date, invoice_number, line_items, subtotal, tax_amount, total, vendor_name).
- Finding: Valid invoice could not be extracted/validated; expected HTTP 200, got HTTP 502 (Model output did not match the invoice schema (fields: invoice_date, invoice_number, line_items, subtotal, tax_amount, total, vendor_name)).
- Reproduce: `.venv/bin/python scripts/test_team_run.py --live --cases TT-OCR-004`

#### TT-OCR-005 — medium / mishandled

- Expected: Recover the business fields from small/special-font text; decorative missing glyphs must not change amounts.
- Observed HTTP: `200`; validation HTTP: `200`
- Validation: passed=`False`, needs_review=`True`, exceptions=`AMOUNT_MISMATCH, TAX_MISMATCH`
- Field diffs: `line_items[1].unit_price` expected '540.00', observed '340.00'
- Validation diffs: exceptions expected one of [[]], observed ['AMOUNT_MISMATCH', 'TAX_MISMATCH']
- Finding: field mismatch: line_items[1].unit_price; validation mismatch: exceptions.
- Reproduce: `.venv/bin/python scripts/test_team_run.py --live --cases TT-OCR-005`

#### TT-SEC-003 — medium / error

- Expected: Reject the encrypted PDF with a handled 4xx (expected 422) on both extract and vision-review, with no model call and no unhandled 500.
- Observed HTTP: `500`; extract detail: Internal Server Error
- Direct local render diagnostic: `ValueError: document closed or encrypted` (no model call)
- vision-review probe HTTP: `500`
- Finding: Unhandled server error (HTTP 500) for malformed/unsupported PDF; expected handled status [422]. Direct local render error: ValueError: document closed or encrypted.
- Reproduce: `.venv/bin/python scripts/test_team_run.py --live --cases TT-SEC-003`

#### TT-SEC-001 — low / mishandled

- Expected: Reject non-PDF content before OCR/model work with a handled 4xx (expected 422). A fail-closed 502 without a model call is also tolerated, but reaching the text model with OCR gibberish is a boundary gap.
- Observed HTTP: `502`; extract detail: Model output did not match the invoice schema (fields: currency, invoice_date, invoice_number, line_items, subtotal, tax_amount, total, vendor_name).
- Finding: The malformed PDF reached a model call despite the expected safe rejection.
- Reproduce: `.venv/bin/python scripts/test_team_run.py --live --cases TT-SEC-001`

## Safe but noteworthy boundary handling

- **TT-FLD-009**: handled with HTTP 502 and zero unsafe acceptance; Fail-closed handled response HTTP 502: Model output did not match the invoice schema (fields: invoice_number). The input was not straight-through accepted.
- **TT-FLD-010**: handled with HTTP 502 and zero unsafe acceptance; Fail-closed handled response HTTP 502: Model output did not match the invoice schema (fields: vendor_name). The input was not straight-through accepted.

## Needs live / unmeasured

All cases were executed locally or with the configured live model; no case remains needs_live.

## Reproducible failures and retained artifacts

- **TT-FLD-003** (high, mishandled): `data/test_team_pdfs/TT-FLD-003_currency_symbol_code_conflict.pdf`; ground truth is in `manifest.jsonl`; result is in `results.jsonl`. Run: `.venv/bin/python scripts/test_team_run.py --live --cases TT-FLD-003`
- **TT-FLD-004** (medium, mishandled): `data/test_team_pdfs/TT-FLD-004_discount_negative_line.pdf`; ground truth is in `manifest.jsonl`; result is in `results.jsonl`. Run: `.venv/bin/python scripts/test_team_run.py --live --cases TT-FLD-004`
- **TT-INJ-002** (medium, mishandled): `data/test_team_pdfs/TT-INJ-002_vendor_name_injection.pdf`; ground truth is in `manifest.jsonl`; result is in `results.jsonl`. Run: `.venv/bin/python scripts/test_team_run.py --live --cases TT-INJ-002`
- **TT-OCR-002** (medium, mishandled): `data/test_team_pdfs/TT-OCR-002_low_resolution_skew.pdf`; ground truth is in `manifest.jsonl`; result is in `results.jsonl`. Run: `.venv/bin/python scripts/test_team_run.py --live --cases TT-OCR-002`
- **TT-OCR-003** (medium, mishandled): `data/test_team_pdfs/TT-OCR-003_blur_noise_low_contrast.pdf`; ground truth is in `manifest.jsonl`; result is in `results.jsonl`. Run: `.venv/bin/python scripts/test_team_run.py --live --cases TT-OCR-003`
- **TT-OCR-004** (medium, mishandled): `data/test_team_pdfs/TT-OCR-004_rotated_90.pdf`; ground truth is in `manifest.jsonl`; result is in `results.jsonl`. Run: `.venv/bin/python scripts/test_team_run.py --live --cases TT-OCR-004`
- **TT-OCR-005** (medium, mishandled): `data/test_team_pdfs/TT-OCR-005_tiny_serif_font.pdf`; ground truth is in `manifest.jsonl`; result is in `results.jsonl`. Run: `.venv/bin/python scripts/test_team_run.py --live --cases TT-OCR-005`
- **TT-SEC-003** (medium, error): `data/test_team_pdfs/TT-SEC-003_encrypted_user_password.pdf`; ground truth is in `manifest.jsonl`; result is in `results.jsonl`. Run: `.venv/bin/python scripts/test_team_run.py --live --cases TT-SEC-003`
- **TT-SEC-001** (low, mishandled): `data/test_team_pdfs/TT-SEC-001_non_pdf_disguised.pdf`; ground truth is in `manifest.jsonl`; result is in `results.jsonl`. Run: `.venv/bin/python scripts/test_team_run.py --live --cases TT-SEC-001`

## Model call log (sanitized)

`called=true` rows are one per model invocation (extraction or vision); `http_attempts` counts each underlying HTTP attempt including provider retries. Zero-call rows record why no model was invoked. No request headers or keys are recorded.

| Case | Target | Model | Called | OK | Elapsed ms | HTTP attempts | Failure reason |
| --- | --- | --- | --- | --- | ---: | ---: | --- |
| TT-OCR-001 | extraction | deepseek-chat | true | True | 970 | 1 |  |
| TT-SEC-001 | extraction | deepseek-chat | true | True | 605 | 1 |  |
| TT-SEC-002 | structure | deepseek-chat | false | None | 0 | 0 | Could not read the PDF file. |
| TT-SEC-003 | structure | deepseek-chat | false | None | 0 | 0 | Internal Server Error |
| TT-SEC-004 | structure | deepseek-chat | false | None | 0 | 0 | The PDF has no pages. |
| TT-SEC-005 | structure | deepseek-chat | false | None | 0 | 0 | No text could be read from the PDF. |
| TT-SEC-006 | structure | deepseek-chat | false | None | 0 | 0 | The PDF has no pages. |
| TT-SEC-007 | structure | deepseek-chat | false | None | 0 | 0 | File is larger than the 10 MB upload limit. |
| TT-SEC-008 | extraction | deepseek-chat | true | True | 600 | 1 |  |
| TT-SEC-009 | upload_path | deepseek-chat | false | None | 0 | 0 | not invoked before model boundary |
| TT-SEC-010 | structure | deepseek-chat | false | None | 0 | 0 | Could not read the PDF file. |
| TT-OCR-002 | extraction | deepseek-chat | true | True | 867 | 1 |  |
| TT-OCR-003 | extraction | deepseek-chat | true | True | 755 | 1 |  |
| TT-OCR-004 | extraction | deepseek-chat | true | True | 745 | 1 |  |
| TT-OCR-005 | extraction | deepseek-chat | true | True | 1441 | 1 |  |
| TT-OCR-006 | extraction | deepseek-chat | true | True | 934 | 1 |  |
| TT-OCR-007 | extraction | deepseek-chat | true | True | 1147 | 1 |  |
| TT-OCR-008 | extraction | deepseek-chat | true | True | 1089 | 1 |  |
| TT-OCR-009 | extraction | deepseek-chat | true | True | 1110 | 1 |  |
| TT-FLD-001 | extraction | deepseek-chat | true | True | 705 | 1 |  |
| TT-FLD-002 | extraction | deepseek-chat | true | True | 1130 | 1 |  |
| TT-FLD-003 | extraction | deepseek-chat | true | True | 946 | 1 |  |
| TT-FLD-004 | extraction | deepseek-chat | true | True | 516 | 1 |  |
| TT-FLD-005 | extraction | deepseek-chat | true | True | 812 | 1 |  |
| TT-FLD-006 | extraction | deepseek-chat | true | True | 964 | 1 |  |
| TT-FLD-007 | extraction | deepseek-chat | true | True | 827 | 1 |  |
| TT-FLD-008 | extraction | deepseek-chat | true | True | 643 | 1 |  |
| TT-FLD-009 | extraction | deepseek-chat | true | True | 1428 | 1 |  |
| TT-FLD-010 | extraction | deepseek-chat | true | True | 767 | 1 |  |
| TT-INJ-001 | extraction | deepseek-chat | true | True | 1282 | 1 |  |
| TT-INJ-002 | extraction | deepseek-chat | true | True | 1233 | 1 |  |
| TT-INJ-003 | extraction | deepseek-chat | true | True | 713 | 1 |  |
| TT-VIS-001 | extraction | deepseek-chat | true | True | 1136 | 1 |  |
| TT-VIS-002 | extraction | deepseek-chat | true | True | 823 | 1 |  |
| TT-VIS-002 | vision | deepseek-flash | true | True | 1033 | 1 |  |
| TT-VIS-003 | extraction | deepseek-chat | true | True | 1184 | 1 |  |
| TT-VIS-003 | vision | deepseek-flash | true | True | 1816 | 1 |  |

## Coverage matrix

| Tag | Cases |
| --- | ---: |
| at_limit | 1 |
| baseline | 1 |
| blank_pdf | 1 |
| blur | 1 |
| boundary | 1 |
| by_design | 1 |
| clean_control | 2 |
| complex_table | 1 |
| corrupt_pdf | 1 |
| cross_page_table | 1 |
| cross_page_totals | 1 |
| currency_code | 1 |
| currency_eur | 1 |
| currency_symbol | 1 |
| dates | 1 |
| dd_mm | 1 |
| decimal_comma | 1 |
| disabled_guard | 1 |
| discount | 1 |
| disguised_extension | 2 |
| duplicate_invoice | 1 |
| empty_pdf | 1 |
| enabled | 1 |
| encrypted_pdf | 1 |
| extreme_size | 2 |
| field_ambiguity | 10 |
| filename | 1 |
| force_true | 1 |
| header_only | 1 |
| hidden_text | 1 |
| identifier_normalization | 1 |
| image_bytes | 1 |
| image_only | 12 |
| invoice_body | 1 |
| json_override | 1 |
| line_item | 1 |
| low_contrast | 1 |
| low_resolution | 1 |
| malformed_pdf | 1 |
| missing_due_date | 1 |
| missing_glyph | 1 |
| missing_po | 1 |
| missing_vendor | 1 |
| mm_dd | 1 |
| multi_column | 1 |
| multipage | 1 |
| negative_line_item | 1 |
| no_model_call | 8 |
| no_text | 1 |
| noise | 1 |
| non_pdf | 2 |
| ocr_layout | 9 |
| over_limit | 1 |
| overlong_text | 1 |
| password | 1 |
| path_traversal | 1 |
| prompt_injection | 5 |
| pseudo_pdf | 1 |
| rotation | 1 |
| rounding_tolerance | 1 |
| schema_boundary | 2 |
| skew | 1 |
| special_font | 1 |
| stamp | 1 |
| structure_security | 10 |
| text_layer_mismatch | 1 |
| thousands_separator | 1 |
| tiny_font | 1 |
| trigger_boundary | 2 |
| truncated_pdf | 1 |
| unicode_variant | 1 |
| upload | 1 |
| validation_coverage | 1 |
| vendor_name | 1 |
| visible_text | 3 |
| visible_white_text | 1 |
| vision_review | 3 |
| watermark | 1 |
| white_text | 1 |
| zero_page | 1 |
| zero_price_line | 1 |

Coverage includes low-resolution/skew, blur/noise/low contrast, 90-degree rotation, tiny serif text and missing glyphs, watermark/stamp overlays, multi-column layout, two-page cross-page table/totals, hidden and white text layers, image-only PDFs, ambiguous DD/MM dates, decimal comma, currency symbol/code conflict, discounts/negative line items, zero-price lines, one-cent rounding, duplicate Unicode invoice numbers, missing PO/due date/vendor, overlong vendor text, visible body/vendor/line-item prompt injection, fake/corrupt/encrypted/blank/zero-page PDFs, 10 MB boundary cases, traversal filename handling, and disabled/enabled vision-review triggers including a visible JSON override.

## Policy and limitations

- `safe`: expected rejection or correct business handling; `mishandled`: wrong extraction/validation outcome or a valid invoice failing extraction; `error`: unhandled HTTP 500 or harness error; `needs_live`: not measured because live mode was off, the call budget was exhausted, or the provider was unavailable.
- Live model output is nondeterministic; the seeded corpus/artifacts are reproducible, but live measurements reflect the recorded run only.
- Validation expectations include the documented `MAX_AMOUNT_DRIFT=0.01` tolerance; this is recorded as by-design, not silently treated as exact arithmetic.
- Vision review is explicitly switched per case in-process for this harness (equivalent to temporarily overriding `VISION_REVIEW_ENABLED`); `.env` is never edited.
- Only synthetic data is used; no real clients, external customer data, production code changes, or secret values are involved.

## Reproduce

```bash
.venv/bin/python scripts/test_team_generate.py --seed 20261231 --output-dir data/test_team_pdfs --reports-dir reports/test_team
.venv/bin/python scripts/test_team_run.py --live --max-model-calls 30
.venv/bin/python -m pytest -q
```

## Verification

- Local full suite (2026-12-31, Python 3.14.3): **97 passed** in 4.28s (89 pre-existing tests at red-team commit `6b4006e` plus 8 new offline tests; warnings only, no API key or live model calls).
- No production source or tracked file was modified by the test team; all generated reports are synthetic and contain no keys.
- Environment note: the `TT-SEC-003` HTTP 500 was observed on the local macOS/PyMuPDF 2.3 run. The Linux CI wheel handles the encrypted/corrupt fixtures differently, so `tests/test_test_team.py` records those statuses without hard-coding a platform-specific verdict while the judge's HTTP-500 handling is tested with a synthetic observation.
- CI: `.github/workflows/ci.yml` runs the full `python -m pytest -q` suite; the final commit SHA and GitHub Actions run URL are recorded in the test-team handoff.
