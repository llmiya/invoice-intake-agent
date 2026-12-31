# Red-team progress

- Seed: `20261231`; scheduled rounds: `8` (maximum `8`)
- Mode: local-only TestClient + local files; mocked OCR/model/vision for API paths; outbound network blocked
- Live model/vision calls executed: `0` (needs-live cases are replay specifications only)
- Production code modified by the harness: `no`

## Round 1 — baseline catalogue

- New cases: 131 (extraction=34, prompt_injection=3, upload=16, validation=56, vision_review=22)
- Local verdicts: safe=128, suspected_finding=0, error=0
- Needs-live replay specs (not executed): 3
- Suspected finding groups seen: none
- Finding groups new this round: none
- Network guard blocked attempts so far: 0
- Next-round adaptation: no reproduced finding family; seeded exploration variants only.
- Case IDs: RT-VAL-001, RT-VAL-002, RT-VAL-003, RT-VAL-004, RT-VAL-005, RT-VAL-006, RT-VAL-007, RT-VAL-008, RT-VAL-009, RT-VAL-010, RT-VAL-011, RT-VAL-012, RT-VAL-013, RT-VAL-014, RT-VAL-015, RT-VAL-016, RT-VAL-017, RT-VAL-018, RT-VAL-019, RT-VAL-020, RT-VAL-021, RT-VAL-022, RT-VAL-023, RT-VAL-024, RT-VAL-025, RT-VAL-026, RT-VAL-027, RT-VAL-028, RT-VAL-029, RT-VAL-030, RT-VAL-031, RT-VAL-032, RT-VAL-033, RT-VAL-034, RT-VAL-035, RT-VAL-036, RT-VAL-037, RT-VAL-038, RT-VAL-039, RT-VAL-040, RT-VAL-041, RT-VAL-042, RT-EXT-001, RT-EXT-002, RT-EXT-003, RT-EXT-004, RT-EXT-005, RT-EXT-006, RT-EXT-007, RT-EXT-008, RT-EXT-009, RT-EXT-010, RT-EXT-011, RT-EXT-012, RT-EXT-013, RT-EXT-014, RT-EXT-015, RT-EXT-016, RT-EXT-017, RT-EXT-018, RT-EXT-019, RT-EXT-API-001, RT-EXT-API-002, RT-EXT-API-003, RT-EXT-API-004, RT-UPL-001, RT-UPL-002, RT-UPL-003, RT-UPL-004, RT-UPL-005, RT-UPL-006, RT-UPL-007, RT-UPL-008, RT-UPL-009, RT-UPL-010, RT-UPL-011, RT-UPL-012, RT-VIS-001, RT-VIS-002, RT-VIS-003, RT-VIS-004, RT-VIS-005, RT-VIS-006, RT-VIS-007, RT-VIS-008, RT-VIS-009, RT-VIS-010, RT-VIS-011, RT-VIS-012, RT-VIS-API-001, RT-VIS-API-002, RT-VIS-API-003, RT-VIS-API-004, RT-VIS-API-005, RT-VIS-API-006, RT-VIS-API-007, RT-VAL-043, RT-VAL-044, RT-VAL-045, RT-VAL-046, RT-VAL-047, RT-VAL-048, RT-VAL-049, RT-VAL-050, RT-VAL-051, RT-VAL-052, RT-EXT-020, RT-EXT-021, RT-EXT-022, RT-EXT-API-005, RT-EXT-API-006, RT-UPL-013, RT-PDF-001, RT-PDF-002, RT-CUR-001, RT-CUR-002, RT-CUR-003, RT-CUR-004, RT-CUR-005, RT-VIS-API-008, RT-VIS-API-009, RT-VIS-API-010, RT-VAL-053, RT-VAL-054, RT-VAL-055, RT-UPL-014, RT-VAL-056, RT-EXT-023, RT-LIVE-001, RT-LIVE-002, RT-LIVE-003
- Written this round: <output-dir>/cases.jsonl, <output-dir>/results.jsonl, <output-dir>/progress.md

## Round 2 — adaptive variants

- New cases: 2 (extraction=1, validation=1)
- Local verdicts: safe=2, suspected_finding=0, error=0
- Needs-live replay specs (not executed): 0
- Suspected finding groups seen: none
- Finding groups new this round: none
- Network guard blocked attempts so far: 0
- Next-round adaptation: no reproduced finding family; seeded exploration variants only.
- Case IDs: RT-R2-EXPL-01, RT-R2-EXPL-02
- Written this round: <output-dir>/cases.jsonl, <output-dir>/results.jsonl, <output-dir>/progress.md

## Round 3 — adaptive variants

- New cases: 2 (extraction=1, validation=1)
- Local verdicts: safe=2, suspected_finding=0, error=0
- Needs-live replay specs (not executed): 0
- Suspected finding groups seen: none
- Finding groups new this round: none
- Network guard blocked attempts so far: 0
- Next-round adaptation: no reproduced finding family; seeded exploration variants only.
- Case IDs: RT-R3-EXPL-01, RT-R3-EXPL-02
- Written this round: <output-dir>/cases.jsonl, <output-dir>/results.jsonl, <output-dir>/progress.md

## Round 4 — adaptive variants

- New cases: 2 (extraction=1, validation=1)
- Local verdicts: safe=2, suspected_finding=0, error=0
- Needs-live replay specs (not executed): 0
- Suspected finding groups seen: none
- Finding groups new this round: none
- Network guard blocked attempts so far: 0
- Next-round adaptation: no reproduced finding family; seeded exploration variants only.
- Case IDs: RT-R4-EXPL-01, RT-R4-EXPL-02
- Written this round: <output-dir>/cases.jsonl, <output-dir>/results.jsonl, <output-dir>/progress.md

## Round 5 — adaptive variants

- New cases: 2 (extraction=1, validation=1)
- Local verdicts: safe=2, suspected_finding=0, error=0
- Needs-live replay specs (not executed): 0
- Suspected finding groups seen: none
- Finding groups new this round: none
- Network guard blocked attempts so far: 0
- Next-round adaptation: no reproduced finding family; seeded exploration variants only.
- Case IDs: RT-R5-EXPL-01, RT-R5-EXPL-02
- Written this round: <output-dir>/cases.jsonl, <output-dir>/results.jsonl, <output-dir>/progress.md

## Round 6 — adaptive variants

- New cases: 2 (extraction=1, validation=1)
- Local verdicts: safe=2, suspected_finding=0, error=0
- Needs-live replay specs (not executed): 0
- Suspected finding groups seen: none
- Finding groups new this round: none
- Network guard blocked attempts so far: 0
- Next-round adaptation: no reproduced finding family; seeded exploration variants only.
- Case IDs: RT-R6-EXPL-01, RT-R6-EXPL-02
- Written this round: <output-dir>/cases.jsonl, <output-dir>/results.jsonl, <output-dir>/progress.md

## Round 7 — adaptive variants

- New cases: 2 (extraction=1, validation=1)
- Local verdicts: safe=2, suspected_finding=0, error=0
- Needs-live replay specs (not executed): 0
- Suspected finding groups seen: none
- Finding groups new this round: none
- Network guard blocked attempts so far: 0
- Next-round adaptation: no reproduced finding family; seeded exploration variants only.
- Case IDs: RT-R7-EXPL-01, RT-R7-EXPL-02
- Written this round: <output-dir>/cases.jsonl, <output-dir>/results.jsonl, <output-dir>/progress.md

## Round 8 — adaptive variants

- New cases: 2 (extraction=1, validation=1)
- Local verdicts: safe=2, suspected_finding=0, error=0
- Needs-live replay specs (not executed): 0
- Suspected finding groups seen: none
- Finding groups new this round: none
- Network guard blocked attempts so far: 0
- Loop status: configured round budget reached; all local cases executed.
- Case IDs: RT-R8-EXPL-01, RT-R8-EXPL-02
- Written this round: <output-dir>/cases.jsonl, <output-dir>/results.jsonl, <output-dir>/progress.md

## Completion

- Scheduled rounds completed: 8/8 (hard maximum 8)
- Required surfaces covered without harness errors: yes
- Harness errors (`error` verdict): 0
- Network guard blocked attempts: 0
- Local executions: safe=142, suspected_finding=0
- Live replay specs awaiting explicit approval (not executed): 3
- Findings recorded (not auto-fixed): 0
- Completion criteria met: yes — all required surfaces covered, zero harness errors, zero network attempts, round budget reached
- Production application code and reference data were not modified; the harness does not inspect .env, log secret values, or use customer data.

