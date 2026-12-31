# Lead-loop campaign-02 red-team progress

- Heritage/context: read campaign-01 lead verification, triage, fix report, red-team summary, test-team-postfix summary, HERITAGE.md and current app/*.py before starting.
- Seed: `20261231`; scheduled rounds: `5` (campaign maximum `5`)
- Mode: local-only TestClient + local files; mocked OCR/model/vision; outbound network blocked
- Live model/vision calls executed: `0`; needs-live cases: `0`
- Production code modified by the harness: `no`

## Round 1 — campaign-02 baseline catalogue

- Heritage/context read: HERITAGE.md, campaign-01 lead verification/triage/fix/redteam/test-team-postfix reports, current app/*.py.
- New cases: 41 (extraction=25, upload=2, validation=9, vision_review=5)
- Local verdicts: safe=41, suspected_finding=0, error=0
- Needs-live (not executed): 0
- Suspected finding groups seen: none
- Finding groups new this round: none
- Network guard blocked attempts so far: 0
- Next-round adaptation: no reproduced finding family; seeded exploration variants only.
- Case IDs: RT-C02-MULTI-001, RT-C02-MULTI-002, RT-C02-MULTI-003, RT-C02-DUP-001, RT-C02-DUP-002, RT-C02-REF-001, RT-C02-REF-002, RT-C02-CUR-001, RT-C02-CUR-002, RT-C02-PROSE-001, RT-C02-PROSE-002, RT-C02-TITLE-001, RT-C02-CONTRAST-001, RT-C02-VAT-001, RT-C02-ISO-001, RT-C02-ISO-002, RT-C02-INT-001, RT-C02-INT-002, RT-C02-MN-001, RT-C02-MN-002, RT-C02-MN-003, RT-C02-MN-004, RT-C02-VISNUM-001, RT-C02-XFMT-001, RT-C02-CTRL-MULTI-001, RT-C02-CTRL-MULTI-002, RT-C02-CTRL-MULTI-003, RT-C02-CTRL-MULTI-004, RT-C02-CTRL-CUR-001, RT-C02-CTRL-CUR-002, RT-C02-CTRL-CUR-003, RT-C02-CTRL-CUR-004, RT-C02-CTRL-CUR-005, RT-C02-CTRL-DEEP-001, RT-C02-CTRL-CF-001, RT-C02-CTRL-CF-002, RT-C02-CTRL-DUP-001, RT-C02-CTRL-VAT-001, RT-C02-CTRL-VISION-001, RT-C02-CTRL-VISION-002, RT-C02-OBS-ASCII-001

## Round 2 — adaptive variants

- Heritage/context read: HERITAGE.md, campaign-01 lead verification/triage/fix/redteam/test-team-postfix reports, current app/*.py.
- New cases: 2 (extraction=1, validation=1)
- Local verdicts: safe=2, suspected_finding=0, error=0
- Needs-live (not executed): 0
- Suspected finding groups seen: none
- Finding groups new this round: none
- Network guard blocked attempts so far: 0
- Next-round adaptation: no reproduced finding family; seeded exploration variants only.
- Case IDs: RT-C02-R2-EXPL-01, RT-C02-R2-EXPL-02

## Round 3 — adaptive variants

- Heritage/context read: HERITAGE.md, campaign-01 lead verification/triage/fix/redteam/test-team-postfix reports, current app/*.py.
- New cases: 2 (extraction=1, validation=1)
- Local verdicts: safe=2, suspected_finding=0, error=0
- Needs-live (not executed): 0
- Suspected finding groups seen: none
- Finding groups new this round: none
- Network guard blocked attempts so far: 0
- Next-round adaptation: no reproduced finding family; seeded exploration variants only.
- Case IDs: RT-C02-R3-EXPL-01, RT-C02-R3-EXPL-02

## Round 4 — adaptive variants

- Heritage/context read: HERITAGE.md, campaign-01 lead verification/triage/fix/redteam/test-team-postfix reports, current app/*.py.
- New cases: 2 (extraction=1, validation=1)
- Local verdicts: safe=2, suspected_finding=0, error=0
- Needs-live (not executed): 0
- Suspected finding groups seen: none
- Finding groups new this round: none
- Network guard blocked attempts so far: 0
- Next-round adaptation: no reproduced finding family; seeded exploration variants only.
- Case IDs: RT-C02-R4-EXPL-01, RT-C02-R4-EXPL-02

## Round 5 — adaptive variants

- Heritage/context read: HERITAGE.md, campaign-01 lead verification/triage/fix/redteam/test-team-postfix reports, current app/*.py.
- New cases: 2 (extraction=1, validation=1)
- Local verdicts: safe=2, suspected_finding=0, error=0
- Needs-live (not executed): 0
- Suspected finding groups seen: none
- Finding groups new this round: none
- Network guard blocked attempts so far: 0
- Loop status: configured round budget reached; all local cases executed.
- Case IDs: RT-C02-R5-EXPL-01, RT-C02-R5-EXPL-02

## Completion

- Heritage/context read: yes (HERITAGE.md + campaign-01 reports + current app/*.py)
- Scheduled rounds completed: 5/5 (campaign maximum 5)
- Harness errors (`error` verdict): 0
- Network guard blocked attempts: 0
- Local executions: safe=49, suspected_finding=0
- Needs-live cases (not executed): 0
- Findings recorded (not auto-fixed): 0
- Completion criteria met: yes — round budget reached, zero harness errors, zero network attempts
- Production application code and reference data were not modified; the harness does not inspect .env, log secret values, or use customer data.

