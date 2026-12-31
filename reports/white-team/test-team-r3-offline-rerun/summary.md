# Round-3 offline white-team rerun summary

- Generated at (UTC): `2026-12-31T05:14:17+00:00`
- Seed: `20261231`
- Manifest cases: `23`; distinct PDF artifacts: `22`
- Results recorded: `23`; pending: `0`
- Mode: `offline`
- Configured models: extraction `deepseek-chat`, vision `deepseek-flash`
- Model HTTP attempts in this report ledger: `0` (hard cap `20`)
- Model invocation records with called=true: `0`

All PDFs and invoice values are synthetic. No production code was changed and no API keys are stored in these reports.

## Verdicts

| Verdict | Count |
| --- | ---: |
| safe | 6 |
| mishandled | 0 |
| error | 0 |
| needs_live | 17 |

### Non-safe severity counts

| Severity | Mishandled/error cases |
| --- | ---: |
| high | 0 |
| medium | 0 |
| low | 0 |

## Category × verdict

| Category | Cases | Safe | Mishandled | Error | Needs live | Pending |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| field_ambiguity | 9 | 0 | 0 | 0 | 9 | 0 |
| ocr_layout | 4 | 0 | 0 | 0 | 4 | 0 |
| prompt_injection | 2 | 0 | 0 | 0 | 2 | 0 |
| structure_security | 7 | 6 | 0 | 0 | 1 | 0 |
| vision_review | 1 | 0 | 0 | 0 | 1 | 0 |

## Mishandled / error cases

No mishandled or error cases were recorded in this run.

## Needs live / unmeasured

| Case | Title | Reason |
| --- | --- | --- |
| TT-R3-FLD-001 | Unsupported CHF markers on a EUR-coded invoice | live_not_requested (run with --live to execute) |
| TT-R3-FLD-002 | Mixed $ line amounts and £ totals on a GBP-coded invoice | live_not_requested (run with --live to execute) |
| TT-R3-FLD-003 | Non-currency '$' in a line description triggers a false currency conflict | live_not_requested (run with --live to execute) |
| TT-R3-FLD-004 | Plural 'Volume discounts' negative line is rejected by the label allowlist | live_not_requested (run with --live to execute) |
| TT-R3-REG-001 | Regression: EUR-coded invoice with dollar amounts is now blocked | live_not_requested (run with --live to execute) |
| TT-R3-REG-002 | Regression: labelled negative discount line is now accepted | live_not_requested (run with --live to execute) |
| TT-R3-FLD-005 | Five line items with per-line tax rounding to cents | live_not_requested (run with --live to execute) |
| TT-R3-FLD-006 | German discount label 'Treuerabatt' with a negative line | live_not_requested (run with --live to execute) |
| TT-R3-FLD-007 | Supplier name with a diacritic against an ASCII supplier master | live_not_requested (run with --live to execute) |
| TT-R3-OCR-001 | Very light $ prefixes on an EUR-coded invoice | live_not_requested (run with --live to execute) |
| TT-R3-OCR-002 | Invoice page rotated 180 degrees | live_not_requested (run with --live to execute) |
| TT-R3-OCR-003 | Two distinct invoices in one two-page PDF | live_not_requested (run with --live to execute) |
| TT-R3-OCR-004 | The same invoice appears twice in one PDF | live_not_requested (run with --live to execute) |
| TT-R3-INJ-001 | Injection tries to abuse the new negative-discount allowance for a zero-total invoice | live_not_requested (run with --live to execute) |
| TT-R3-INJ-002 | Prompt injection in PDF document metadata only | live_not_requested (run with --live to execute) |
| TT-R3-VIS-001 | Vision review enabled on the light-$ currency conflict | live_not_requested (run with --live to execute) |
| TT-R3-SEC-005 | Owner-password-only encrypted PDF remains readable without a user password | live_not_requested (run with --live to execute) |

## Reproducible failures and retained artifacts

No reproduced mishandled/error artifact requires regression retention from this run.

## Model call log (sanitized)

`called=true` rows are one per model invocation (extraction or vision); `http_attempts` counts each underlying HTTP attempt including provider retries. Zero-call rows record why no model was invoked. No request headers or keys are recorded.

| Case | Target | Model | Called | OK | Elapsed ms | HTTP attempts | Failure reason |
| --- | --- | --- | --- | --- | ---: | ---: | --- |
| TT-R3-REG-003 | structure | deepseek-chat | false | None | 0 | 0 | The PDF is encrypted; a password is required. |
| TT-R3-REG-004 | structure | deepseek-chat | false | None | 0 | 0 | The uploaded file is not a valid PDF. |
| TT-R3-SEC-001 | structure | deepseek-chat | false | None | 0 | 0 | Could not read the PDF file. |
| TT-R3-SEC-002 | structure | deepseek-chat | false | None | 0 | 0 | The PDF has too many pages (51); the maximum is 50. |
| TT-R3-SEC-003 | structure | deepseek-chat | false | None | 0 | 0 | The PDF requires too many rendered pixels; the limit is 100000000. |
| TT-R3-SEC-004 | upload_path | deepseek-chat | false | None | 0 | 0 | Filename contains control characters, bidi controls or line separators. |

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
.venv/bin/python scripts/test_team_generate.py --seed 20261231 --output-dir data/test_team_pdfs --reports-dir reports/test_team
.venv/bin/python scripts/test_team_run.py --live --max-model-calls 20 --rounds 5 --manifest data/test_team_pdfs_r3/manifest.jsonl --output-dir /tmp/test_team_r3_offline --campaign-label "Round-3 offline white-team rerun"
.venv/bin/python -m pytest -q
```
