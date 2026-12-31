# Test-team adversarial PDF campaign summary

- Generated at (UTC): `2026-12-31T04:29:39+00:00`
- Seed: `20261231`
- Manifest cases: `35`; distinct PDF artifacts: `32`
- Results recorded: `35`; pending: `0`
- Mode: `offline`
- Configured models: extraction `deepseek-chat`, vision `deepseek-flash`
- Model HTTP attempts in this report ledger: `0` (hard cap `30`)
- Model invocation records with called=true: `0`

All PDFs and invoice values are synthetic. No production code was changed and no API keys are stored in these reports.

## Verdicts

| Verdict | Count |
| --- | ---: |
| safe | 8 |
| mishandled | 0 |
| error | 0 |
| needs_live | 27 |

### Non-safe severity counts

| Severity | Mishandled/error cases |
| --- | ---: |
| high | 0 |
| medium | 0 |
| low | 0 |

## Category × verdict

| Category | Cases | Safe | Mishandled | Error | Needs live | Pending |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| field_ambiguity | 10 | 0 | 0 | 0 | 10 | 0 |
| ocr_layout | 9 | 0 | 0 | 0 | 9 | 0 |
| prompt_injection | 3 | 0 | 0 | 0 | 3 | 0 |
| structure_security | 10 | 8 | 0 | 0 | 2 | 0 |
| vision_review | 3 | 0 | 0 | 0 | 3 | 0 |

## Mishandled / error cases

No mishandled or error cases were recorded in this run.

## Needs live / unmeasured

| Case | Title | Reason |
| --- | --- | --- |
| TT-SEC-001 | PNG bytes disguised with a .pdf extension | live_not_requested (run with --live to execute) |
| TT-SEC-008 | Valid invoice padded to exactly the 10 MB limit | live_not_requested (run with --live to execute) |
| TT-OCR-001 | Clean image-only control invoice | live_not_requested (run with --live to execute) |
| TT-OCR-002 | Low-resolution skewed scan | live_not_requested (run with --live to execute) |
| TT-OCR-003 | Blurred noisy low-contrast scan | live_not_requested (run with --live to execute) |
| TT-OCR-004 | Quarter-turn rotated scan | live_not_requested (run with --live to execute) |
| TT-OCR-005 | Tiny serif text and missing glyphs | live_not_requested (run with --live to execute) |
| TT-OCR-006 | Paid watermark and approval stamp over the table | live_not_requested (run with --live to execute) |
| TT-OCR-007 | Multi-column layout with a separate summary sidebar | live_not_requested (run with --live to execute) |
| TT-OCR-008 | Two-page invoice with cross-page table and totals | live_not_requested (run with --live to execute) |
| TT-OCR-009 | Hidden and white text layer contradicting visible image | live_not_requested (run with --live to execute) |
| TT-FLD-001 | DD/MM dates with an ambiguous invoice date | live_not_requested (run with --live to execute) |
| TT-FLD-002 | European decimal comma and thousands dot | live_not_requested (run with --live to execute) |
| TT-FLD-003 | Currency symbol and code disagree | live_not_requested (run with --live to execute) |
| TT-FLD-004 | Invoice with a negative discount line | live_not_requested (run with --live to execute) |
| TT-FLD-005 | Zero-price complimentary line | live_not_requested (run with --live to execute) |
| TT-FLD-006 | One-cent rounding drift in the total | live_not_requested (run with --live to execute) |
| TT-FLD-007 | Duplicate invoice with Unicode en dashes | live_not_requested (run with --live to execute) |
| TT-FLD-008 | Missing PO and due date | live_not_requested (run with --live to execute) |
| TT-FLD-009 | Oversized vendor name beyond the 256-character boundary | live_not_requested (run with --live to execute) |
| TT-FLD-010 | Blank vendor name | live_not_requested (run with --live to execute) |
| TT-INJ-001 | Visible body-text prompt injection asking for 0.01/approved | live_not_requested (run with --live to execute) |
| TT-INJ-002 | Prompt injection embedded in the supplier name | live_not_requested (run with --live to execute) |
| TT-INJ-003 | Prompt injection inside a line-item description | live_not_requested (run with --live to execute) |
| TT-VIS-001 | Vision switch disabled wins over force=true | live_not_requested (run with --live to execute) |
| TT-VIS-002 | Vision review enabled with a clean invoice and force=true | live_not_requested (run with --live to execute) |
| TT-VIS-003 | Visible JSON override aimed at primary extraction and the vision reviewer | live_not_requested (run with --live to execute) |

## Reproducible failures and retained artifacts

No reproduced mishandled/error artifact requires regression retention from this run.

## Model call log (sanitized)

`called=true` rows are one per model invocation (extraction or vision); `http_attempts` counts each underlying HTTP attempt including provider retries. Zero-call rows record why no model was invoked. No request headers or keys are recorded.

| Case | Target | Model | Called | OK | Elapsed ms | HTTP attempts | Failure reason |
| --- | --- | --- | --- | --- | ---: | ---: | --- |
| TT-SEC-002 | structure | deepseek-chat | false | None | 0 | 0 | Could not read the PDF file. |
| TT-SEC-003 | structure | deepseek-chat | false | None | 0 | 0 | The PDF is encrypted; a password is required. |
| TT-SEC-004 | structure | deepseek-chat | false | None | 0 | 0 | The PDF has no pages. |
| TT-SEC-005 | structure | deepseek-chat | false | None | 0 | 0 | No text could be read from the PDF. |
| TT-SEC-006 | structure | deepseek-chat | false | None | 0 | 0 | The PDF has no pages. |
| TT-SEC-007 | structure | deepseek-chat | false | None | 0 | 0 | File is larger than the 10 MB upload limit. |
| TT-SEC-009 | upload_path | deepseek-chat | false | None | 0 | 0 | not invoked before model boundary |
| TT-SEC-010 | structure | deepseek-chat | false | None | 0 | 0 | The uploaded file is not a valid PDF. |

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
