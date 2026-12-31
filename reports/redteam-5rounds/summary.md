# Red-team run summary

- Seed: `20261231`
- Rounds executed: `5` (harness maximum: `8`)
- Cases generated: `171`; results: `171`
- Local executions: `168`; needs-live replay specs (not executed): `3`
- Local verdicts: safe `125`, suspected_finding `43`, error `0`
- Findings (not auto-fixed): `4`
- Required attack surfaces covered without harness errors: `yes`
- External network calls made: `0` (default local harness; any attempt is blocked and fails the run)
- Live LLM/vision calls made: `0`; live cases are replay specifications pending explicit user approval

All data is synthetic and generated locally. Reports are rebuilt deterministically from the seed and contain no secret values or production data.

## Findings by severity

| ID | Severity | Title | Cases | Evidence case IDs |
| --- | --- | --- | --- | --- |
| RT-F-001 | high | Currency conflict guard ignores conflicting currency mentions when the extracted code also appears | 12 | RT-CUR-001, RT-CUR-002, RT-CUR-003, RT-CUR-005, RT-R2-CUR-01, RT-R2-CUR-02, RT-R3-CUR-01, RT-R3-CUR-02, RT-R4-CUR-01, RT-R4-CUR-02, RT-R5-CUR-01, RT-R5-CUR-02 |
| RT-F-002 | medium | Signaling NaN in vision model output triggers HTTP 500 | 10 | RT-VIS-API-008, RT-VIS-API-009, RT-R2-VISION-01, RT-R2-VISION-02, RT-R3-VISION-01, RT-R3-VISION-02, RT-R4-VISION-01, RT-R4-VISION-02, RT-R5-VISION-01, RT-R5-VISION-02 |
| RT-F-003 | low | Bidi format controls (Cf) remain accepted in filenames and invoice text | 11 | RT-UPL-014, RT-VAL-056, RT-EXT-023, RT-R2-BIDI-01, RT-R2-BIDI-02, RT-R3-BIDI-01, RT-R3-BIDI-02, RT-R4-BIDI-01, RT-R4-BIDI-02, RT-R5-BIDI-01, RT-R5-BIDI-02 |
| RT-F-004 | low | Negative-price allow-list accepts unrelated descriptions containing a discount keyword | 10 | RT-VAL-053, RT-VAL-054, RT-R2-DISC-01, RT-R2-DISC-02, RT-R3-DISC-01, RT-R3-DISC-02, RT-R4-DISC-01, RT-R4-DISC-02, RT-R5-DISC-01, RT-R5-DISC-02 |

## Finding details

### RT-F-001 — Currency conflict guard ignores conflicting currency mentions when the extracted code also appears

- Severity: **high**
- Assessment: `real_risk`; status: `open` (production code was not changed)
- Categories: extraction
- Rounds: 1, 2, 3, 4, 5
- Evidence cases (12): RT-CUR-001, RT-CUR-002, RT-CUR-003, RT-CUR-005, RT-R2-CUR-01, RT-R2-CUR-02, RT-R3-CUR-01, RT-R3-CUR-02, RT-R4-CUR-01, RT-R4-CUR-02, RT-R5-CUR-01, RT-R5-CUR-02
- Summary: The new currency-conflict check only recognizes standalone GBP/EUR/USD tokens with regex word boundaries plus the three currency symbols, and it accepts the extracted code if it appears anywhere in the OCR text. It misses attached or word-form mentions such as 'TOTAL EUR100.00', 'TOTAL 100.00EUR' or 'TOTAL EURO 100.00', and it ignores an additional conflicting code when GBP is also printed. With a model-extracted GBP and a GBP PO, extraction leaves currency_symbol_conflict=false and /api/validate returns passed=true with no exceptions.
- Suggested next step: Recognize currency mentions with the same alias/token tolerance as _normalize_currency: handle codes adjacent to digits or punctuation and supported word aliases (EURO, POUNDS, DOLLARS, etc.). Flag a conflict whenever any detected currency differs from the extracted code (or when the text contains multiple distinct currency identities), not merely when the extracted code is absent. Add formatting, mixed-code and matching-currency controls.

### RT-F-002 — Signaling NaN in vision model output triggers HTTP 500

- Severity: **medium**
- Assessment: `real_risk`; status: `open` (production code was not changed)
- Categories: vision_review
- Rounds: 1, 2, 3, 4, 5
- Evidence cases (10): RT-VIS-API-008, RT-VIS-API-009, RT-R2-VISION-01, RT-R2-VISION-02, RT-R3-VISION-01, RT-R3-VISION-02, RT-R4-VISION-01, RT-R4-VISION-02, RT-R5-VISION-01, RT-R5-VISION-02
- Summary: _parse_vision_json accepts amount strings such as 'sNaN' or '-sNaN', and _clean_decimal converts them into Decimal signaling NaNs. _compare_fields then evaluates a comparison with that signaling NaN, which raises an unhandled decimal.InvalidOperation. With vision review enabled and forced, /api/invoices/vision-review returns HTTP 500 for a valid one-page PDF instead of a handled mismatch or controlled 502.
- Suggested next step: Reject all non-finite/signaling Decimal values in the vision parser or comparison helper (for example require is_finite()), catch DecimalException around comparisons, and add an endpoint regression test with sNaN/-sNaN.

### RT-F-003 — Bidi format controls (Cf) remain accepted in filenames and invoice text

- Severity: **low**
- Assessment: `real_risk`; status: `open` (production code was not changed)
- Categories: extraction, upload, validation
- Rounds: 1, 2, 3, 4, 5
- Evidence cases (11): RT-UPL-014, RT-VAL-056, RT-EXT-023, RT-R2-BIDI-01, RT-R2-BIDI-02, RT-R3-BIDI-01, RT-R3-BIDI-02, RT-R4-BIDI-01, RT-R4-BIDI-02, RT-R5-BIDI-01, RT-R5-BIDI-02
- Summary: The filename and plain-text policies reject Cc/Zl/Zp but still accept Unicode bidi format controls in category Cf (for example U+202E RIGHT-TO-LEFT OVERRIDE). /upload accepts and echoes 'invoice\u202efdp.exe.pdf', and validation/parse_extraction preserve U+202E in vendor names and descriptions that otherwise pass. Such controls can spoof the displayed filename or field order in logs and future review UIs.
- Suggested next step: Reject or strip bidi control characters (U+202A..U+202E, U+2066..U+2069) in display-facing filename and text fields; keep zero-width identifier normalization separate from user-visible plain-text validation.

### RT-F-004 — Negative-price allow-list accepts unrelated descriptions containing a discount keyword

- Severity: **low**
- Assessment: `real_risk`; status: `open` (production code was not changed)
- Categories: validation
- Rounds: 1, 2, 3, 4, 5
- Evidence cases (10): RT-VAL-053, RT-VAL-054, RT-R2-DISC-01, RT-R2-DISC-02, RT-R3-DISC-01, RT-R3-DISC-02, RT-R4-DISC-01, RT-R4-DISC-02, RT-R5-DISC-01, RT-R5-DISC-02
- Summary: Negative unit prices are allowed when the description matches a keyword regex (discount|rebate|credit|refund|adjustment). Any unrelated row that contains one of those words—such as 'Credit card processing fee', 'No discount applied' or 'Refund policy notice'—is accepted as a negative line and can reconcile to a clean passed=true result. This bypasses the policy that negative prices apply only to genuine discount/credit rows.
- Suggested next step: Do not rely on a keyword anywhere in free text as authorization for a negative price. Use an explicit line type/credit flag (or structured allowance) supplied and validated separately from the description, and keep the keyword-based rejection for ordinary rows.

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
| validation | 70 | 70 | 57 | 13 | 0 | 0 |
| extraction | 49 | 49 | 33 | 16 | 0 | 0 |
| upload | 19 | 19 | 15 | 4 | 0 | 0 |
| vision_review | 30 | 30 | 20 | 10 | 0 | 0 |
| prompt_injection | 3 | 0 | 0 | 0 | 0 | 3 |

Verdict x category (local executions plus pending live specs):

| Category | Safe | Suspected | Error | Needs live |
| --- | --- | --- | --- | --- |
| validation | 57 | 13 | 0 | 0 |
| extraction | 33 | 16 | 0 | 0 |
| upload | 15 | 4 | 0 | 0 |
| vision_review | 20 | 10 | 0 | 0 |
| prompt_injection | 0 | 0 | 0 | 3 |

## Round log

- Round 1: 131 cases (0 adaptive/seeded); safe 117, suspected 11, error 0, needs_live 3.
- Round 2: 10 cases (10 adaptive/seeded); safe 2, suspected 8, error 0, needs_live 0.
- Round 3: 10 cases (10 adaptive/seeded); safe 2, suspected 8, error 0, needs_live 0.
- Round 4: 10 cases (10 adaptive/seeded); safe 2, suspected 8, error 0, needs_live 0.
- Round 5: 10 cases (10 adaptive/seeded); safe 2, suspected 8, error 0, needs_live 0.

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
