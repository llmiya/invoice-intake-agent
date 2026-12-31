# Lead-loop campaign-02 red-team summary

Heritage: this campaign continues the same red-team sub-agent from
campaign-01. It was run after reading
`reports/lead-loop/campaign-01/verification/lead-verification.md`,
`triage/findings.md`, `fix/fix-report.md`, `redteam/summary.md`,
`test-team-postfix/summary.md`, `legacy/HERITAGE.md` and the current
`app/*.py` at HEAD `5cbed8d` (campaign-01 fixes accepted, 283 passed).
Previously fixed families are exercised only as regression controls.

- Seed: `20261231`
- Rounds executed: `5` (campaign maximum: `5`)
- Cases generated: `49`; results: `49`
- Local executions: `49`; needs-live replay specs: `0`
- Local verdict distribution: safe `49`, suspected_finding `0`, error `0`
- Findings (not auto-fixed): `0` (high `0`, medium `0`, low `0`)
- External network calls made: `0` (NetworkGuard blocks any attempt and would fail the run)
- Live LLM/vision calls made: `0`; all model/OCR/vision boundaries are mocked in-process
- needs-live cases in this campaign: `0`

All data is synthetic. `.env` and key material were never read or
printed; production code, reference data, campaign-01 and older archived
reports were not modified.

## Findings by severity

No suspected findings were produced by the oracle set.

## Finding details

None.

## Design decisions and observations

| Case | Residual severity | Observation |
| --- | --- | --- |
| RT-C02-OBS-ASCII-001 | low | BY DESIGN / residual risk: _norm_identifier deliberately does not fold ASCII lookalikes 0/O and 1/I. A printed letter O in place of a zero therefore bypasses duplicate detection (passed=true, no warnings). This is documented in the validation code comment as a deliberate distinction between different invoice numbers. |

## Regression controls (campaign-01 fixes still hold)

| Control case | Verdict | Assessment |
| --- | --- | --- |
| RT-C02-CTRL-MULTI-001 | safe | none |
| RT-C02-CTRL-MULTI-002 | safe | none |
| RT-C02-CTRL-MULTI-003 | safe | none |
| RT-C02-CTRL-MULTI-004 | safe | none |
| RT-C02-CTRL-CUR-001 | safe | none |
| RT-C02-CTRL-CUR-002 | safe | none |
| RT-C02-CTRL-CUR-003 | safe | none |
| RT-C02-CTRL-CUR-004 | safe | none |
| RT-C02-CTRL-CUR-005 | safe | none |
| RT-C02-CTRL-DEEP-001 | safe | none |
| RT-C02-CTRL-CF-001 | safe | none |
| RT-C02-CTRL-CF-002 | safe | none |
| RT-C02-CTRL-DUP-001 | safe | none |
| RT-C02-CTRL-VAT-001 | safe | none |
| RT-C02-CTRL-VISION-001 | safe | none |
| RT-C02-CTRL-VISION-002 | safe | none |

## Coverage by category

| Category | Results | Safe | Suspected | Error | Needs live |
| --- | --- | --- | --- | --- | --- |
| validation | 13 | 13 | 0 | 0 | 0 |
| extraction | 29 | 29 | 0 | 0 | 0 |
| upload | 2 | 2 | 0 | 0 | 0 |
| vision_review | 5 | 5 | 0 | 0 | 0 |

## Round log

- Round 1: 41 cases (0 adaptive/seeded); safe 41, suspected 0, error 0, needs_live 0.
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
.venv/bin/python scripts/redteam_campaign02.py --seed 20261231 --rounds 5 \
  --output-dir reports/lead-loop/campaign-02/redteam
.venv/bin/python -m pytest -q tests/test_redteam_campaign02.py
.venv/bin/python -m pytest -q
```

The focused repro test for each finding is the `-k` command listed in its
detail section; those tests assert the safe expectation and are marked
xfail while the finding remains open.
