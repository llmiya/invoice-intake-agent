# Lead-loop campaign-01 red-team summary

Heritage: this campaign was run by the successor red-team sub-agent after
reading `reports/lead-loop/campaign-01/legacy/HERITAGE.md` and the archived
red-team/white-team reports; it continues from the post-fix baseline at
HEAD `0551d0c` without re-reporting the 15 previously fixed finding families.

- Seed: `20261231`
- Rounds executed: `5` (campaign maximum: `5`)
- Cases generated: `35`; results: `35`
- Local executions: `35`; needs-live replay specs: `0`
- Local verdict distribution: safe `35`, suspected_finding `0`, error `0`
- Findings (not auto-fixed): `0` (high `0`, medium `0`, low `0`)
- External network calls made: `0` (NetworkGuard blocks any attempt and would fail the run)
- Live LLM/vision calls made: `0`; all model/OCR/vision boundaries are mocked in-process
- needs-live cases in this campaign: `0`

All data is synthetic and generated locally. `.env` and key material were
never read or printed; production code, reference data and archived reports
were not modified.

## Findings by severity

No suspected findings were produced by the oracle set.

## Finding details

None.

## Design decisions and observations

| Case | Residual severity | Observation |
| --- | --- | --- |
| RT-C01-OBS-TAX-001 | low | BY DESIGN / residual risk: 200 lines of 0.05 at 10% have an aggregate tax of 1.00 but a per-line-rounded sum of 2.00; the stated tax 2.00 passes. The per-line rounding allowance can therefore overstate/understate tax by up to ~1.00 (N*0.005) while passed=true. |
| RT-C01-OBS-MULTI-REF-001 | low | CONSERVATIVE BY DESIGN: an invoice that merely references a prior invoice number in its text is blocked as MULTIPLE_INVOICES_DETECTED; a false-positive review cost, fail-closed rather than silent approval. |

## Regression controls (old fixes still hold)

| Control case | Verdict | Assessment |
| --- | --- | --- |
| RT-C01-CTRL-CUR-001 | safe | none |
| RT-C01-CTRL-MULTI-001 | safe | none |
| RT-C01-CTRL-BIDI-001 | safe | none |
| RT-C01-CTRL-BIDI-002 | safe | none |
| RT-C01-CTRL-DUP-001 | safe | none |
| RT-C01-CTRL-NONFINITE-001 | safe | none |
| RT-C01-CTRL-OVERFLOW-001 | safe | none |
| RT-C01-CTRL-VISION-SNAN-001 | safe | none |
| RT-C01-CTRL-DISC-001 | safe | none |
| RT-C01-CTRL-DISC-002 | safe | none |

## Coverage by category

| Category | Results | Safe | Suspected | Error | Needs live |
| --- | --- | --- | --- | --- | --- |
| validation | 11 | 11 | 0 | 0 | 0 |
| extraction | 19 | 19 | 0 | 0 | 0 |
| upload | 2 | 2 | 0 | 0 | 0 |
| vision_review | 3 | 3 | 0 | 0 | 0 |

## Round log

- Round 1: 27 cases (0 adaptive/seeded); safe 27, suspected 0, error 0, needs_live 0.
- Round 2: 2 cases (2 adaptive/seeded); safe 2, suspected 0, error 0, needs_live 0.
- Round 3: 2 cases (2 adaptive/seeded); safe 2, suspected 0, error 0, needs_live 0.
- Round 4: 2 cases (2 adaptive/seeded); safe 2, suspected 0, error 0, needs_live 0.
- Round 5: 2 cases (2 adaptive/seeded); safe 2, suspected 0, error 0, needs_live 0.

## Verdict policy

- `safe`: local execution matched the safety oracle (including by-design observations and regression controls).
- `suspected_finding`: the target violated the safety oracle, including an unhandled exception that became HTTP 500; recorded, not auto-fixed.
- `error`: the harness could not execute/judge a case; a clean completion requires zero.
- Assessment labels: `real_risk`, `by_design`, `needs_live`, `harness_error`.

## Reproduce

```bash
.venv/bin/python scripts/redteam_campaign01.py --seed 20261231 --rounds 5 \
  --output-dir reports/lead-loop/campaign-01/redteam
.venv/bin/python -m pytest -q tests/test_redteam_campaign01.py
.venv/bin/python -m pytest -q
```

The focused repro test for each finding is the `-k` command listed in its
detail section; those tests assert the safe expectation and are marked
xfail while the finding remains open. A real-OCR (Tesseract) local
verification of the merged two-invoice text and the fully faint currency
PDF is recorded in `local-ocr-verification.md`.
