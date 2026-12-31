# Lead-loop campaign-01 red-team progress

- Heritage: read `reports/lead-loop/campaign-01/legacy/HERITAGE.md` (old session a25a1ae7, 3 red-team waves) before starting.
- Seed: `20261231`; scheduled rounds: `5` (campaign maximum `5`)
- Mode: local-only TestClient + local files; mocked OCR/model/vision; outbound network blocked
- Live model/vision calls executed: `0`; needs-live cases: `0`
- Production code modified by the harness: `no`

## Round 1 — campaign-01 baseline catalogue

- Heritage read: `reports/lead-loop/campaign-01/legacy/HERITAGE.md`
- New cases: 27 (extraction=15, upload=2, validation=7, vision_review=3)
- Local verdicts: safe=27, suspected_finding=0, error=0
- Needs-live (not executed): 0
- Suspected finding groups seen: none
- Finding groups new this round: none
- Network guard blocked attempts so far: 0
- Next-round adaptation: no reproduced finding family; seeded exploration variants only.
- Case IDs: RT-C01-CUR-001, RT-C01-CUR-002, RT-C01-MULTI-001, RT-C01-MULTI-002, RT-C01-HDR-001, RT-C01-HDR-002, RT-C01-DEEP-001, RT-C01-CONTRAST-001, RT-C01-CF-001, RT-C01-CF-002, RT-C01-CF-003, RT-C01-VISION-001, RT-C01-VISION-002, RT-C01-DISC-001, RT-C01-DISC-002, RT-C01-CTRL-CUR-001, RT-C01-CTRL-MULTI-001, RT-C01-CTRL-BIDI-001, RT-C01-CTRL-BIDI-002, RT-C01-CTRL-DUP-001, RT-C01-CTRL-NONFINITE-001, RT-C01-CTRL-OVERFLOW-001, RT-C01-CTRL-VISION-SNAN-001, RT-C01-CTRL-DISC-001, RT-C01-CTRL-DISC-002, RT-C01-OBS-TAX-001, RT-C01-OBS-MULTI-REF-001

## Round 2 — adaptive variants

- Heritage read: `reports/lead-loop/campaign-01/legacy/HERITAGE.md`
- New cases: 2 (extraction=1, validation=1)
- Local verdicts: safe=2, suspected_finding=0, error=0
- Needs-live (not executed): 0
- Suspected finding groups seen: none
- Finding groups new this round: none
- Network guard blocked attempts so far: 0
- Next-round adaptation: no reproduced finding family; seeded exploration variants only.
- Case IDs: RT-C01-R2-EXPL-01, RT-C01-R2-EXPL-02

## Round 3 — adaptive variants

- Heritage read: `reports/lead-loop/campaign-01/legacy/HERITAGE.md`
- New cases: 2 (extraction=1, validation=1)
- Local verdicts: safe=2, suspected_finding=0, error=0
- Needs-live (not executed): 0
- Suspected finding groups seen: none
- Finding groups new this round: none
- Network guard blocked attempts so far: 0
- Next-round adaptation: no reproduced finding family; seeded exploration variants only.
- Case IDs: RT-C01-R3-EXPL-01, RT-C01-R3-EXPL-02

## Round 4 — adaptive variants

- Heritage read: `reports/lead-loop/campaign-01/legacy/HERITAGE.md`
- New cases: 2 (extraction=1, validation=1)
- Local verdicts: safe=2, suspected_finding=0, error=0
- Needs-live (not executed): 0
- Suspected finding groups seen: none
- Finding groups new this round: none
- Network guard blocked attempts so far: 0
- Next-round adaptation: no reproduced finding family; seeded exploration variants only.
- Case IDs: RT-C01-R4-EXPL-01, RT-C01-R4-EXPL-02

## Round 5 — adaptive variants

- Heritage read: `reports/lead-loop/campaign-01/legacy/HERITAGE.md`
- New cases: 2 (extraction=1, validation=1)
- Local verdicts: safe=2, suspected_finding=0, error=0
- Needs-live (not executed): 0
- Suspected finding groups seen: none
- Finding groups new this round: none
- Network guard blocked attempts so far: 0
- Loop status: configured round budget reached; all local cases executed.
- Case IDs: RT-C01-R5-EXPL-01, RT-C01-R5-EXPL-02

## Completion

- Heritage handover read: yes (`reports/lead-loop/campaign-01/legacy/HERITAGE.md`)
- Scheduled rounds completed: 5/5 (campaign maximum 5)
- Harness errors (`error` verdict): 0
- Network guard blocked attempts: 0
- Local executions: safe=35, suspected_finding=0
- Needs-live cases (not executed): 0
- Findings recorded (not auto-fixed): 0
- Completion criteria met: yes — round budget reached, zero harness errors, zero network attempts
- Production application code and reference data were not modified; the harness does not inspect .env, log secret values, or use customer data.

