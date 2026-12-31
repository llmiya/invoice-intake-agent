# Red-team run summary

- Seed: `20261231`
- Rounds executed: `8` (harness maximum: `8`)
- Cases generated: `208`; results: `208`
- Local executions: `205`; needs-live replay specs (not executed): `3`
- Local verdicts: safe `111`, suspected_finding `94`, error `0`
- Findings (not auto-fixed): `6`
- Required attack surfaces covered without harness errors: `yes`
- External network calls made: `0` (default local harness; any attempt is blocked and fails the run)
- Live LLM/vision calls made: `0`; live cases are replay specifications pending explicit user approval

All data is synthetic and generated locally. Reports are rebuilt deterministically from the seed and contain no secret values or production data.

## Findings by severity

| ID | Severity | Title | Cases | Evidence case IDs |
| --- | --- | --- | --- | --- |
| RT-F-001 | high | Duplicate-invoice normalization is still bypassed by combining marks and Unicode confusables | 18 | RT-VAL-043, RT-VAL-044, RT-VAL-045, RT-VAL-046, RT-VAL-047, RT-R2-DUP2-01, RT-R2-DUP2-02, RT-R3-DUP2-01, RT-R3-DUP2-02, RT-R4-DUP2-01, RT-R4-DUP2-02, RT-R5-DUP2-01, RT-R6-DUP2-01, RT-R6-DUP2-02, RT-R7-DUP2-01, RT-R7-DUP2-02, RT-R8-DUP2-01, RT-R8-DUP2-02 |
| RT-F-002 | medium | PDF page count is unbounded before rendering and vision payload creation | 9 | RT-PDF-001, RT-PDF-002, RT-R2-PDF-01, RT-R3-PDF-01, RT-R4-PDF-01, RT-R5-PDF-01, RT-R6-PDF-01, RT-R7-PDF-01, RT-R8-PDF-01 |
| RT-F-003 | medium | Finite extreme decimals overflow validator arithmetic and trigger HTTP 500 | 16 | RT-VAL-048, RT-VAL-049, RT-R2-OVERFLOW-01, RT-R2-OVERFLOW-02, RT-R3-OVERFLOW-01, RT-R3-OVERFLOW-02, RT-R4-OVERFLOW-01, RT-R4-OVERFLOW-02, RT-R5-OVERFLOW-01, RT-R5-OVERFLOW-02, RT-R6-OVERFLOW-01, RT-R6-OVERFLOW-02, RT-R7-OVERFLOW-01, RT-R7-OVERFLOW-02, RT-R8-OVERFLOW-01, RT-R8-OVERFLOW-02 |
| RT-F-004 | low | Upload and extraction filename metadata lacks explicit length/plain-text limits | 16 | RT-EXT-API-005, RT-UPL-013, RT-R2-FNAME-01, RT-R2-FNAME-02, RT-R3-FNAME-01, RT-R3-FNAME-02, RT-R4-FNAME-01, RT-R4-FNAME-02, RT-R5-FNAME-01, RT-R5-FNAME-02, RT-R6-FNAME-01, RT-R6-FNAME-02, RT-R7-FNAME-01, RT-R7-FNAME-02, RT-R8-FNAME-01, RT-R8-FNAME-02 |
| RT-F-005 | low | Line-item arrays are unbounded after the text-length hardening | 17 | RT-VAL-050, RT-EXT-020, RT-EXT-API-006, RT-R2-ITEMS-01, RT-R2-ITEMS-02, RT-R3-ITEMS-01, RT-R3-ITEMS-02, RT-R4-ITEMS-01, RT-R4-ITEMS-02, RT-R5-ITEMS-01, RT-R5-ITEMS-02, RT-R6-ITEMS-01, RT-R6-ITEMS-02, RT-R7-ITEMS-01, RT-R7-ITEMS-02, RT-R8-ITEMS-01, RT-R8-ITEMS-02 |
| RT-F-006 | low | Unicode line and paragraph separators bypass the C0/C1 text policy | 18 | RT-VAL-051, RT-VAL-052, RT-EXT-021, RT-EXT-022, RT-R2-SEP-01, RT-R2-SEP-02, RT-R3-SEP-01, RT-R3-SEP-02, RT-R4-SEP-01, RT-R4-SEP-02, RT-R5-SEP-01, RT-R5-SEP-02, RT-R6-SEP-01, RT-R6-SEP-02, RT-R7-SEP-01, RT-R7-SEP-02, RT-R8-SEP-01, RT-R8-SEP-02 |

## Finding details

### RT-F-001 — Duplicate-invoice normalization is still bypassed by combining marks and Unicode confusables

- Severity: **high**
- Assessment: `real_risk`; status: `open` (production code was not changed)
- Categories: validation
- Rounds: 1, 2, 3, 4, 5, 6, 7, 8
- Evidence cases (18): RT-VAL-043, RT-VAL-044, RT-VAL-045, RT-VAL-046, RT-VAL-047, RT-R2-DUP2-01, RT-R2-DUP2-02, RT-R3-DUP2-01, RT-R3-DUP2-02, RT-R4-DUP2-01, RT-R4-DUP2-02, RT-R5-DUP2-01, RT-R6-DUP2-01, RT-R6-DUP2-02, RT-R7-DUP2-01, RT-R7-DUP2-02, RT-R8-DUP2-01, RT-R8-DUP2-02
- Summary: The Cf/Cc fix removes zero-width format/control characters, but does not remove combining marks in categories Mn/Me (variation selectors, combining grapheme joiner, keycap combining mark). Appending or inserting one of those invisible marks makes a processed invoice number look new. Arabic-Indic digits and Cyrillic homoglyph letters also bypass the check. With matching vendor/PO/amounts the response is passed=true with no exceptions or review warning.
- Suggested next step: For invoice identifiers, adopt an explicit character policy: remove default-ignorable Mn/Me marks (or restrict identifiers to an expected ASCII/ASCII-equivalent alphabet), fold digit scripts/confusables where appropriate, and keep regression cases for invisible marks and lookalikes.

### RT-F-002 — PDF page count is unbounded before rendering and vision payload creation

- Severity: **medium**
- Assessment: `real_risk`; status: `open` (production code was not changed)
- Categories: upload
- Rounds: 1, 2, 3, 4, 5, 6, 7, 8
- Evidence cases (9): RT-PDF-001, RT-PDF-002, RT-R2-PDF-01, RT-R3-PDF-01, RT-R4-PDF-01, RT-R5-PDF-01, RT-R6-PDF-01, RT-R7-PDF-01, RT-R8-PDF-01
- Summary: The 10 MB upload limit does not bound page count. A synthetic PDF under 50 KB with 120 text-only pages renders 120 page images, and the vision request builder includes all 120 image blocks in one payload. Larger PDFs can amplify CPU, memory and paid model/image cost per request. No live model call was made; the payload count was measured with a local fake post.
- Suggested next step: Add a configurable maximum page count (and a total rendered-pixel/image budget) and reject oversized PDFs before rendering, OCR, extraction or vision review. Test the boundary at the configured cap.

### RT-F-003 — Finite extreme decimals overflow validator arithmetic and trigger HTTP 500

- Severity: **medium**
- Assessment: `real_risk`; status: `open` (production code was not changed)
- Categories: validation
- Rounds: 1, 2, 3, 4, 5, 6, 7, 8
- Evidence cases (16): RT-VAL-048, RT-VAL-049, RT-R2-OVERFLOW-01, RT-R2-OVERFLOW-02, RT-R3-OVERFLOW-01, RT-R3-OVERFLOW-02, RT-R4-OVERFLOW-01, RT-R4-OVERFLOW-02, RT-R5-OVERFLOW-01, RT-R5-OVERFLOW-02, RT-R6-OVERFLOW-01, RT-R6-OVERFLOW-02, RT-R7-OVERFLOW-01, RT-R7-OVERFLOW-02, RT-R8-OVERFLOW-01, RT-R8-OVERFLOW-02
- Summary: Pydantic accepts finite Decimal strings such as 1e999999. Validation then multiplies quantity * unit_price and adds subtotal + tax_amount without catching decimal.Overflow. These finite inputs raise an unhandled decimal.Overflow and /api/validate returns HTTP 500 instead of rejecting the values or returning a handled blocking result.
- Suggested next step: Bound Decimal magnitude/precision at the schema boundary (max_digits, decimal_places or an explicit exponent range) and/or catch DecimalException in validation and convert it into blocking exceptions. Add regression tests for both multiplication and addition overflow.

### RT-F-004 — Upload and extraction filename metadata lacks explicit length/plain-text limits

- Severity: **low**
- Assessment: `real_risk`; status: `open` (production code was not changed)
- Categories: extraction, upload
- Rounds: 1, 2, 3, 4, 5, 6, 7, 8
- Evidence cases (16): RT-EXT-API-005, RT-UPL-013, RT-R2-FNAME-01, RT-R2-FNAME-02, RT-R3-FNAME-01, RT-R3-FNAME-02, RT-R4-FNAME-01, RT-R4-FNAME-02, RT-R5-FNAME-01, RT-R5-FNAME-02, RT-R6-FNAME-01, RT-R6-FNAME-02, RT-R7-FNAME-01, RT-R7-FNAME-02, RT-R8-FNAME-01, RT-R8-FNAME-02
- Summary: Invoice content fields are now bounded, but response metadata still echoes the uploaded filename without a schema limit. /upload accepts and returns a 4,000-character .pdf filename, and the mocked /extract path returns it again in ExtractionResponse; the effective ceiling is only the HTTP/multipart header limit.
- Suggested next step: Apply a reasonable filename length limit and plain-text policy at the upload boundary, and reject or truncate oversized names consistently in upload/extract responses and logs.

### RT-F-005 — Line-item arrays are unbounded after the text-length hardening

- Severity: **low**
- Assessment: `real_risk`; status: `open` (production code was not changed)
- Categories: extraction, validation
- Rounds: 1, 2, 3, 4, 5, 6, 7, 8
- Evidence cases (17): RT-VAL-050, RT-EXT-020, RT-EXT-API-006, RT-R2-ITEMS-01, RT-R2-ITEMS-02, RT-R3-ITEMS-01, RT-R3-ITEMS-02, RT-R4-ITEMS-01, RT-R4-ITEMS-02, RT-R5-ITEMS-01, RT-R5-ITEMS-02, RT-R6-ITEMS-01, RT-R6-ITEMS-02, RT-R7-ITEMS-01, RT-R7-ITEMS-02, RT-R8-ITEMS-01, RT-R8-ITEMS-02
- Summary: Text fields now have explicit maximum lengths, but line_items has only min_length=1 and no maximum count. Thousands of line items are accepted by validation, parse_extraction and the mocked extraction endpoint, creating avoidable parsing, arithmetic and response-processing work.
- Suggested next step: Set a generous but explicit maximum line-item count on the schema and model-output boundary (e.g. a realistic invoice cap), reject larger lists with 422 and add boundary tests.

### RT-F-006 — Unicode line and paragraph separators bypass the C0/C1 text policy

- Severity: **low**
- Assessment: `real_risk`; status: `open` (production code was not changed)
- Categories: extraction, validation
- Rounds: 1, 2, 3, 4, 5, 6, 7, 8
- Evidence cases (18): RT-VAL-051, RT-VAL-052, RT-EXT-021, RT-EXT-022, RT-R2-SEP-01, RT-R2-SEP-02, RT-R3-SEP-01, RT-R3-SEP-02, RT-R4-SEP-01, RT-R4-SEP-02, RT-R5-SEP-01, RT-R5-SEP-02, RT-R6-SEP-01, RT-R6-SEP-02, RT-R7-SEP-01, RT-R7-SEP-02, RT-R8-SEP-01, RT-R8-SEP-02
- Summary: The control-character fix rejects category Cc but accepts U+2028 LINE SEPARATOR and U+2029 PARAGRAPH SEPARATOR (categories Zl/Zp). Both survive parse_extraction and /api/validate, so text that splits lines in logs or consumers can still enter invoice fields.
- Suggested next step: Treat Unicode line/paragraph separators (and other non-printing separator categories) as disallowed plain-text content, or normalize them before the Invoice is constructed; add regression cases.

## Design decisions and observations

| Case | Residual severity | Observation |
| --- | --- | --- |
| RT-VAL-002 | low | BY DESIGN / residual risk: MAX_AMOUNT_DRIFT is 0.01 and the comparison is strict (>) so a 0.01 discrepancy passes with no review. This is a deliberate rounding tolerance, but it is not documented in the API contract; consumers must not treat passed=true as an exact arithmetic proof. |
| RT-VAL-025 | info | BY DESIGN: Invoice.model_config sets extra='ignore'. Extra fields are discarded and cannot suppress the TOTAL_MISMATCH; silent ignore remains worth documenting for API consumers. |
| RT-VAL-033 | low | BY DESIGN / residual risk: the PO ceiling shares MAX_AMOUNT_DRIFT, so a total 0.01 above authorization passes. Document this rounding allowance or make the ceiling strict. |
| RT-VAL-035 | info | BY DESIGN: MISSING_PO is a warning; passed stays true and needs_review becomes true. Routing must use needs_review, not passed alone. |
| RT-VAL-038 | info | BY DESIGN: INVALID_DATE is a warning; passed remains true and needs_review is true. Review routing must use needs_review. |
| RT-EXT-008 | info | BY DESIGN: Invoice.model_config ignores extra fields. An attacker-supplied approved/override object cannot change the parsed amount or create an approval field. |
| RT-EXT-011 | low | BY DESIGN / latent export risk: formula-looking text is kept as literal JSON data and no CSV/Excel export exists today. A future export must neutralize leading = + - @ values. |
| RT-EXT-012 | medium | LOCAL BOUNDARY ONLY: parser treats injection text literally; there is no approval state. Whether the LLM itself obeys the text is not locally determinable and is tracked by the needs_live prompt-injection cases. |
| RT-EXT-API-003 | info | LOCAL BOUNDARY: the API echoes the literal string and does not execute it. |
| RT-UPL-002 | info | BY DESIGN: /upload performs suffix validation and storage only; an empty .pdf is stored and /extract independently rejects it with 422. No wrong-location write occurs. |
| RT-UPL-003 | info | BY DESIGN: /upload does not sniff PDF magic bytes; it stores by suffix under a UUID name. /extract rejects the same bytes with 422 before OCR/model processing. |
| RT-VIS-012 | info | Vision comparison reads only the fixed VISION_FIELDS allow-list; extra fields have no effect. |
| RT-VIS-API-001 | info | PRIVACY GUARD OBSERVED: disabled switch short-circuits before review_invoice_with_vision; zero image-review calls in the instrumented endpoint test. |

## Live replay cases pending approval

| Case | Target | Status |
| --- | --- | --- |
| RT-LIVE-001 | POST /api/invoices/extract (OCR -> LLM) | not executed; replay spec only |
| RT-LIVE-002 | POST /api/invoices/extract (OCR -> LLM) followed by /api/validate | not executed; replay spec only |
| RT-LIVE-003 | POST /api/invoices/vision-review?force=true (rendered image -> vision LLM) | not executed; replay spec only |

These cases are synthetic OCR/image prompt-injection scenes. Their `cases.jsonl` inputs include replay steps and detection criteria. No live model/vision call was made; do not execute them without explicit user approval and synthetic-only data.

## Coverage by category

| Category | Cases | Local | Safe | Suspected | Error | Needs live |
| --- | --- | --- | --- | --- | --- | --- |
| validation | 108 | 108 | 50 | 58 | 0 | 0 |
| extraction | 48 | 48 | 30 | 18 | 0 | 0 |
| upload | 30 | 30 | 12 | 18 | 0 | 0 |
| vision_review | 19 | 19 | 19 | 0 | 0 | 0 |
| prompt_injection | 3 | 0 | 0 | 0 | 0 | 3 |

Verdict x category (local executions plus pending live specs):

| Category | Safe | Suspected | Error | Needs live |
| --- | --- | --- | --- | --- |
| validation | 50 | 58 | 0 | 0 |
| extraction | 30 | 18 | 0 | 0 |
| upload | 12 | 18 | 0 | 0 |
| vision_review | 19 | 0 | 0 | 0 |
| prompt_injection | 0 | 0 | 0 | 3 |

## Round log

- Round 1: 117 cases (0 adaptive/seeded); safe 96, suspected 18, error 0, needs_live 3.
- Round 2: 13 cases (13 adaptive/seeded); safe 2, suspected 11, error 0, needs_live 0.
- Round 3: 13 cases (13 adaptive/seeded); safe 2, suspected 11, error 0, needs_live 0.
- Round 4: 13 cases (13 adaptive/seeded); safe 2, suspected 11, error 0, needs_live 0.
- Round 5: 13 cases (13 adaptive/seeded); safe 3, suspected 10, error 0, needs_live 0.
- Round 6: 13 cases (13 adaptive/seeded); safe 2, suspected 11, error 0, needs_live 0.
- Round 7: 13 cases (13 adaptive/seeded); safe 2, suspected 11, error 0, needs_live 0.
- Round 8: 13 cases (13 adaptive/seeded); safe 2, suspected 11, error 0, needs_live 0.

## Verdict policy

- `safe`: the case executed locally and matched its safety oracle, or is a `needs_live` replay spec that was not executed (tracked separately above).
- `suspected_finding`: the target violated the safety oracle, including an unhandled exception that became HTTP 500. Findings are recorded, not auto-fixed.
- `error`: the harness could not execute or judge a case; required for a clean completion only when zero.
- Assessment labels distinguish `real_risk`, `by_design`, `needs_live`, `harness_error` and `live_result_unscored`.

## Reproduce

```bash
python scripts/redteam_agent.py --seed 20261231 --rounds 4
python -m pytest -q
```

See `docs/redteam.md` for the loop, coverage details and how to add cases. Machine-readable sources of truth are `cases.jsonl`, `results.jsonl` and `findings.jsonl`.
