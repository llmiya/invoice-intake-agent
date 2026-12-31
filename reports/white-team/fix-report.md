# White-team fix report — RT-F-001 … RT-F-005

- Baseline red-team commit: `a2558fc` (`Add local adaptive red-team harness and baseline reports`)
- Baseline pytest: **49 passed**
- Baseline harness (`seed 20261231`, 4 rounds): 132 cases, 129 local executions, 3 needs-live specs, 90 safe, 39 suspected findings in 5 groups
- Original evidence is preserved unchanged in [`reports/redteam/`](../redteam/); it is the archived red-team baseline and was not rewritten.
- Post-fix harness output is in [`reports/white-team/redteam-rerun/`](redteam-rerun/).
- Replay of the original 39 suspected evidence cases is in [`original-evidence-replay.json`](original-evidence-replay.json), produced by `scripts/verify_redteam_evidence.py`.
- Post-fix pytest: **88 passed**.

All data used by the harness and regression tests is synthetic. No `.env` or key material was read, no external DeepSeek/vision call was made, and no other repository was touched.

## Status

| Finding | Severity | Status | Fix | Regression tests |
| --- | --- | --- | --- | --- |
| RT-F-001 | high | fixed | Normalize identifiers before duplicate/PO matching | `test_duplicate_invoice_blocks_unicode_and_whitespace_variants` |
| RT-F-002 | medium | fixed | Reject negative monetary fields before tolerance comparison | `test_negative_monetary_amounts_block_even_within_tolerance` |
| RT-F-003 | medium | fixed | Reject non-finite Decimals at the schema boundary; JSON-safe 422 handler | `test_validate_endpoint_rejects_raw_nonfinite_json_numbers` |
| RT-F-004 | low | fixed | Explicit control-character policy: trim outer whitespace, reject remaining C0/C1 controls with 422 | `test_parse_extraction_rejects_control_characters`, `test_parse_extraction_rejects_control_characters_in_description`, `test_extract_endpoint_maps_control_characters_to_422` |
| RT-F-005 | low | fixed | Bounded text schema + extraction-boundary length checks | `test_parse_extraction_rejects_oversized_text_fields`, `test_parse_extraction_rejects_oversized_line_description`, `test_extract_endpoint_rejects_oversized_model_text`, `test_validate_endpoint_rejects_oversized_text`, `test_validate_endpoint_rejects_oversized_line_description` |

### RT-F-001 — duplicate-invoice Unicode bypass

`app/validation.py` now distinguishes identifier normalization from human-text normalization:

- `_norm_identifier` (invoice numbers and PO numbers): Unicode NFKC, remove format/control characters (`Cf` / `Cc`: zero-width characters, BOM, etc.), map Unicode dashes (`U+2010`–`U+2015`, `U+2212`) to ASCII `-`, remove whitespace, casefold.
- `_norm_text` (vendor and supplier names): NFKC, remove format/control characters, map dashes, collapse whitespace, casefold.
- The processed-ledger duplicate check applies identifier normalization to the invoice number and text normalization to the vendor, so zero-width, BOM, full-width and non-breaking-hyphen variants still match.

### RT-F-002 — negative amounts inside the 0.01 tolerance

`app/validation.py` now checks `subtotal`, `tax_amount` and `total` for negativity before the tolerance comparison. A negative field is always blocking (`AMOUNT_MISMATCH`, `TAX_MISMATCH`, or `TOTAL_MISMATCH` respectively, with a message stating the amount must be non-negative). A negative invoice can no longer pass merely because its absolute error is at most `MAX_AMOUNT_DRIFT`.

The deliberate positive rounding tolerance is unchanged: a positive discrepancy of exactly `0.01` still passes (`test_positive_rounding_drift_within_tolerance_is_still_allowed`).

### RT-F-003 — non-finite JSON and JSON-safe validation errors

- Every monetary `Decimal` field on `Invoice`, `LineItem`, and `PurchaseOrder` uses Pydantic `allow_inf_nan=False`, so `NaN`, `Infinity`, `-Infinity` and overflowed tokens such as `1e309` are rejected at the request/schema boundary with HTTP 422.
- `app/main.py` adds a `RequestValidationError` handler that sanitizes non-finite numbers before serializing the error detail, so the validation error path never tries to emit invalid JSON and never returns HTTP 500.

Model *output* handling keeps the existing separate contract: non-finite model numbers are an invalid model response and are mapped to a handled HTTP 502 with the existing “did not match the invoice schema” message (`test_extract_endpoint_maps_nonfinite_model_output_to_502`).

### RT-F-004 — control characters in model output

Policy: **reject, do not silently strip**.

- `parse_extraction` trims only leading/trailing whitespace, then rejects any remaining C0/C1 control character (`Unicode category Cc`: NUL, CR, LF, tab, C1 controls, etc.) in `invoice_number`, `vendor_name`, `vendor_address`, `customer_name`, `po_number`, and line-item `description`.
- The violation raises `ExtractionParseError` with `status_code = 422`; `/api/invoices/extract` and `/api/invoices/vision-review` propagate that status through the existing `ExtractionError` handling.
- The same `Cc` rejection is enforced by the `Invoice` / `LineItem` Pydantic schema, so `/api/validate` also returns 422 for control characters in structured input.

Zero-width/format characters (`Cf`) remain accepted by the schema and are normalized for duplicate/PO/vendor matching as described in RT-F-001.

### RT-F-005 — unbounded text fields

Defined limits in `app/models.py` and enforced in both the Pydantic schema (HTTP 422) and the extraction boundary (clear `ExtractionParseError` with status 422 before an `Invoice` is constructed):

| Field | Maximum length |
| --- | ---: |
| `invoice_number` | 128 |
| `vendor_name` | 256 |
| `vendor_address` | 512 |
| `customer_name` | 256 |
| `po_number` | 128 |
| line-item `description` | 512 |

Model-output text fields must also be scalar text; a JSON object/array supplied for a text field is rejected with 422 instead of being coerced through `str(...)` into a misleading value.

## Preserved design decisions

- `MAX_AMOUNT_DRIFT = 0.01` for positive subtotal/tax/total/PO-ceiling discrepancies: unchanged.
- `Invoice.model_config = ConfigDict(extra="ignore")`: unchanged.
- `MISSING_PO` and `INVALID_DATE` remain warnings (`passed=true`, `needs_review=true`): unchanged.
- `/upload` remains suffix-checked storage-only; `/extract` keeps its 415/413/422/502/503 status contract except that model text content violations (oversized/control-character/non-scalar text) now return 422 with a clear parse message.
- Non-finite model output remains a handled 502; non-finite JSON request input is a 422.
- Formula-looking text remains literal JSON data (no export path was added).

## Harness rerun and replay

Fresh local harness run after the fixes:

```bash
python scripts/redteam_agent.py --seed 20261231 --rounds 4 --output-dir reports/white-team/redteam-rerun
```

Result: **105 cases, 102 local executions, 3 needs-live replay specs (not executed), 102 safe, 0 suspected_finding, 0 error, 0 findings, 0 network attempts, 0 live calls.** The case count is lower than the 132-case red-team baseline because adaptive rounds only generate finding-family mutations when the previous round reproduced that family; with all five families fixed, later rounds add only the two seeded exploration cases. Outputs are archived in [`reports/white-team/redteam-rerun/`](redteam-rerun/).

Replay of the *original* 39 suspected evidence cases against the fixed code:

```bash
python scripts/verify_redteam_evidence.py
```

Result: **39/39 safe**; per finding: `duplicate_unicode` 6/6, `negative_tolerance` 8/8, `nonfinite_json_500` 10/10, `control_chars` 4/4, `unbounded_text` 11/11; network attempts 0. Details in [`original-evidence-replay.json`](original-evidence-replay.json).

### Harness tooling correction

For `RT-EXT-API-004`, the archived catalog built its mock model output as `json.dumps(_model(vendor_name=repeat_text("V", 20000)))`, which serialized the compact `$repeat` marker as a dict-shaped string instead of expanding 20,000 characters. The executor now expands a dict/list `mock_model_output` through `materialize` before JSON-encoding it, and `RT-EXT-API-004` stores the compact `$repeat` spec directly (so `cases.jsonl` stays compact). This makes the case test what its oracle and description always intended: a real 20,000-character vendor name is rejected with HTTP 422. The archived baseline reports under `reports/redteam/` are untouched.

## Test summary

- Full suite: `.venv/bin/python -m pytest -q` → **88 passed** (49 baseline + 39 new parameterized regression cases).
- Harness unit/integration tests included in the suite, including local reproducibility and zero-network checks.
- No live/needs-live case was executed.

## Changed files

- `app/models.py` — text length limits, control-character rejection, finite Decimal constraint.
- `app/validation.py` — identifier/text normalization; negative-amount blocking.
- `app/main.py` — JSON-safe `RequestValidationError` 422 handler.
- `app/extraction.py` — explicit control-character/length/type policy at the model boundary; 422 status for text content violations.
- `tests/test_validation.py`, `tests/test_api.py`, `tests/test_extraction.py` — regression coverage.
- `redteam/catalog.py`, `redteam/executors.py` — expand compact mock model output correctly for RT-EXT-API-004.
- `scripts/verify_redteam_evidence.py` — local replay verification script.
- `reports/white-team/` — this report, rerun artifacts and original-evidence replay.
- `README.md`, `docs/redteam.md` — post-fix contract, counts and report references.
