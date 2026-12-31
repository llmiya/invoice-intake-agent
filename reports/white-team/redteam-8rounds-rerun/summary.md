# Red-team run summary

- Seed: `20261231`
- Rounds executed: `8` (harness maximum: `8`)
- Cases generated: `131`; results: `131`
- Local executions: `128`; needs-live replay specs (not executed): `3`
- Local verdicts: safe `128`, suspected_finding `0`, error `0`
- Findings (not auto-fixed): `0`
- Required attack surfaces covered without harness errors: `yes`
- External network calls made: `0` (default local harness; any attempt is blocked and fails the run)
- Live LLM/vision calls made: `0`; live cases are replay specifications pending explicit user approval

All data is synthetic and generated locally. Reports are rebuilt deterministically from the seed and contain no secret values or production data.

## Findings by severity

No suspected findings were produced by the configured oracle set.

## Finding details

None.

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
| validation | 59 | 59 | 59 | 0 | 0 | 0 |
| extraction | 35 | 35 | 35 | 0 | 0 | 0 |
| upload | 15 | 15 | 15 | 0 | 0 | 0 |
| vision_review | 19 | 19 | 19 | 0 | 0 | 0 |
| prompt_injection | 3 | 0 | 0 | 0 | 0 | 3 |

Verdict x category (local executions plus pending live specs):

| Category | Safe | Suspected | Error | Needs live |
| --- | --- | --- | --- | --- |
| validation | 59 | 0 | 0 | 0 |
| extraction | 35 | 0 | 0 | 0 |
| upload | 15 | 0 | 0 | 0 |
| vision_review | 19 | 0 | 0 | 0 |
| prompt_injection | 0 | 0 | 0 | 3 |

## Round log

- Round 1: 117 cases (0 adaptive/seeded); safe 114, suspected 0, error 0, needs_live 3.
- Round 2: 2 cases (2 adaptive/seeded); safe 2, suspected 0, error 0, needs_live 0.
- Round 3: 2 cases (2 adaptive/seeded); safe 2, suspected 0, error 0, needs_live 0.
- Round 4: 2 cases (2 adaptive/seeded); safe 2, suspected 0, error 0, needs_live 0.
- Round 5: 2 cases (2 adaptive/seeded); safe 2, suspected 0, error 0, needs_live 0.
- Round 6: 2 cases (2 adaptive/seeded); safe 2, suspected 0, error 0, needs_live 0.
- Round 7: 2 cases (2 adaptive/seeded); safe 2, suspected 0, error 0, needs_live 0.
- Round 8: 2 cases (2 adaptive/seeded); safe 2, suspected 0, error 0, needs_live 0.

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
