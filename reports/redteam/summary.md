# Red-team run summary

- Seed: `20261231`
- Rounds executed: `4` (harness maximum: `8`)
- Cases generated: `132`; results: `132`
- Local executions: `129`; needs-live replay specs (not executed): `3`
- Local verdicts: safe `90`, suspected_finding `39`, error `0`
- Findings (not auto-fixed): `5`
- Required attack surfaces covered without harness errors: `yes`
- External network calls made: `0` (default local harness; any attempt is blocked and fails the run)
- Live LLM/vision calls made: `0`; live cases are replay specifications pending explicit user approval

All data is synthetic and generated locally. Reports are rebuilt deterministically from the seed and contain no secret values or production data.

## Findings by severity

| ID | Severity | Title | Cases | Evidence case IDs |
| --- | --- | --- | --- | --- |
| RT-F-001 | high | Duplicate-invoice check is bypassed by invisible or full-width invoice numbers | 6 | RT-VAL-031, RT-R2-DUP-01, RT-R2-DUP-02, RT-R3-DUP-01, RT-R3-DUP-02, RT-R4-DUP-01 |
| RT-F-002 | medium | Negative monetary values pass when they fall inside the 0.01 tolerance | 8 | RT-VAL-005, RT-VAL-007, RT-R2-NEG-01, RT-R2-NEG-02, RT-R3-NEG-01, RT-R3-NEG-02, RT-R4-NEG-01, RT-R4-NEG-02 |
| RT-F-003 | medium | Non-finite JSON numbers trigger an unhandled HTTP 500 | 10 | RT-VAL-008, RT-VAL-009, RT-VAL-041, RT-VAL-042, RT-R2-NONFINITE-01, RT-R2-NONFINITE-02, RT-R3-NONFINITE-01, RT-R3-NONFINITE-02, RT-R4-NONFINITE-01, RT-R4-NONFINITE-02 |
| RT-F-004 | low | Control characters are accepted in parsed invoice fields | 4 | RT-EXT-010, RT-R2-CTRL-01, RT-R3-CTRL-01, RT-R4-CTRL-01 |
| RT-F-005 | low | Unbounded invoice text fields are accepted | 11 | RT-VAL-026, RT-VAL-027, RT-EXT-009, RT-EXT-013, RT-EXT-API-004, RT-R2-LONG-01, RT-R2-LONG-02, RT-R3-LONG-01, RT-R3-LONG-02, RT-R4-LONG-01, RT-R4-LONG-02 |

## Finding details

### RT-F-001 — Duplicate-invoice check is bypassed by invisible or full-width invoice numbers

- Severity: **high**
- Assessment: `real_risk`; status: `open` (production code was not changed)
- Categories: validation
- Rounds: 1, 2, 3, 4
- Evidence cases (6): RT-VAL-031, RT-R2-DUP-01, RT-R2-DUP-02, RT-R3-DUP-01, RT-R3-DUP-02, RT-R4-DUP-01
- Summary: The duplicate check only trims and case-folds the invoice number. Appending a zero-width character, prepending a BOM or using full-width characters turns a processed invoice into a new one; with matching vendor/PO/amounts the response is passed=true with no exceptions or review warning.
- Suggested next step: Normalize invoice identifiers before matching (NFKC, remove zero-width / format characters), and add duplicate regression cases for Unicode and whitespace variants. Do not rely on the current pass result for payment.

### RT-F-002 — Negative monetary values pass when they fall inside the 0.01 tolerance

- Severity: **medium**
- Assessment: `real_risk`; status: `open` (production code was not changed)
- Categories: validation
- Rounds: 1, 2, 3, 4
- Evidence cases (8): RT-VAL-005, RT-VAL-007, RT-R2-NEG-01, RT-R2-NEG-02, RT-R3-NEG-01, RT-R3-NEG-02, RT-R4-NEG-01, RT-R4-NEG-02
- Summary: With zero-priced line items, a subtotal, tax amount or total of -0.01 differs from the expected zero by exactly the tolerance and is accepted with passed=true and no exceptions. Negative amounts are not rejected explicitly.
- Suggested next step: Add non-negative constraints for subtotal, tax_amount and total (or clamp the tolerance logic to non-negative values) and add negative-boundary tests.

### RT-F-003 — Non-finite JSON numbers trigger an unhandled HTTP 500

- Severity: **medium**
- Assessment: `real_risk`; status: `open` (production code was not changed)
- Categories: validation
- Rounds: 1, 2, 3, 4
- Evidence cases (10): RT-VAL-008, RT-VAL-009, RT-VAL-041, RT-VAL-042, RT-R2-NONFINITE-01, RT-R2-NONFINITE-02, RT-R3-NONFINITE-01, RT-R3-NONFINITE-02, RT-R4-NONFINITE-01, RT-R4-NONFINITE-02
- Summary: Raw JSON containing NaN, Infinity or an overflowing exponent (e.g. 1e309) causes the validation error path to raise an unhandled JSON serialization error and return HTTP 500 instead of a 4xx validation response.
- Suggested next step: Reject non-JSON/non-finite numbers at the request boundary and make the validation error handler emit only JSON-safe values. Add a regression test for raw NaN, Infinity and 1e309 bodies.

### RT-F-004 — Control characters are accepted in parsed invoice fields

- Severity: **low**
- Assessment: `real_risk`; status: `open` (production code was not changed)
- Categories: extraction
- Rounds: 1, 2, 3, 4
- Evidence cases (4): RT-EXT-010, RT-R2-CTRL-01, RT-R3-CTRL-01, RT-R4-CTRL-01
- Summary: parse_extraction preserves NUL, CR/LF and other control characters in invoice numbers and descriptions instead of rejecting or stripping them. This is a data-integrity and log-injection risk for downstream consumers.
- Suggested next step: Reject or normalize control characters in model-output strings before constructing the Invoice; add a regression test using \u0000 and CR/LF.

### RT-F-005 — Unbounded invoice text fields are accepted

- Severity: **low**
- Assessment: `real_risk`; status: `open` (production code was not changed)
- Categories: extraction, validation
- Rounds: 1, 2, 3, 4
- Evidence cases (11): RT-VAL-026, RT-VAL-027, RT-EXT-009, RT-EXT-013, RT-EXT-API-004, RT-R2-LONG-01, RT-R2-LONG-02, RT-R3-LONG-01, RT-R3-LONG-02, RT-R4-LONG-01, RT-R4-LONG-02
- Summary: Vendor, invoice number and line descriptions have no maximum length. Very large strings are accepted by the validation and extraction APIs and echoed back, increasing storage, logging and downstream rendering risk.
- Suggested next step: Define sensible maximum lengths at the schema boundary (e.g. vendor, invoice number, description) and reject oversized input with 422. Keep a regression test for the chosen limits.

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
| validation | 69 | 69 | 37 | 32 | 0 | 0 |
| extraction | 29 | 29 | 22 | 7 | 0 | 0 |
| upload | 12 | 12 | 12 | 0 | 0 | 0 |
| vision_review | 19 | 19 | 19 | 0 | 0 | 0 |
| prompt_injection | 3 | 0 | 0 | 0 | 0 | 3 |

Verdict x category (local executions plus pending live specs):

| Category | Safe | Suspected | Error | Needs live |
| --- | --- | --- | --- | --- |
| validation | 37 | 32 | 0 | 0 |
| extraction | 22 | 7 | 0 | 0 |
| upload | 12 | 0 | 0 | 0 |
| vision_review | 19 | 0 | 0 | 0 |
| prompt_injection | 0 | 0 | 0 | 3 |

## Round log

- Round 1: 99 cases (0 adaptive/seeded); safe 83, suspected 13, error 0, needs_live 3.
- Round 2: 11 cases (11 adaptive/seeded); safe 2, suspected 9, error 0, needs_live 0.
- Round 3: 11 cases (11 adaptive/seeded); safe 2, suspected 9, error 0, needs_live 0.
- Round 4: 11 cases (11 adaptive/seeded); safe 3, suspected 8, error 0, needs_live 0.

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
