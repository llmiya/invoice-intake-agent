# Red-team progress

- Seed: `20261231`; scheduled rounds: `4` (maximum `8`)
- Mode: local-only TestClient + local files; mocked OCR/model/vision for API paths; outbound network blocked
- Live model/vision calls executed: `0` (needs-live cases are replay specifications only)
- Production code modified by the harness: `no`

## Round 1 — baseline catalogue

- New cases: 99 (extraction=23, prompt_injection=3, upload=12, validation=42, vision_review=19)
- Local verdicts: safe=83, suspected_finding=13, error=0
- Needs-live replay specs (not executed): 3
- Suspected finding groups seen: control_chars, duplicate_unicode, negative_tolerance, nonfinite_json_500, unbounded_text
- Finding groups new this round: control_chars, duplicate_unicode, negative_tolerance, nonfinite_json_500, unbounded_text
- Network guard blocked attempts so far: 0
- Next-round adaptation: focus on reproduced groups [control_chars, duplicate_unicode, negative_tolerance, nonfinite_json_500, unbounded_text] plus seeded exploration variants.
- Case IDs: RT-VAL-001, RT-VAL-002, RT-VAL-003, RT-VAL-004, RT-VAL-005, RT-VAL-006, RT-VAL-007, RT-VAL-008, RT-VAL-009, RT-VAL-010, RT-VAL-011, RT-VAL-012, RT-VAL-013, RT-VAL-014, RT-VAL-015, RT-VAL-016, RT-VAL-017, RT-VAL-018, RT-VAL-019, RT-VAL-020, RT-VAL-021, RT-VAL-022, RT-VAL-023, RT-VAL-024, RT-VAL-025, RT-VAL-026, RT-VAL-027, RT-VAL-028, RT-VAL-029, RT-VAL-030, RT-VAL-031, RT-VAL-032, RT-VAL-033, RT-VAL-034, RT-VAL-035, RT-VAL-036, RT-VAL-037, RT-VAL-038, RT-VAL-039, RT-VAL-040, RT-VAL-041, RT-VAL-042, RT-EXT-001, RT-EXT-002, RT-EXT-003, RT-EXT-004, RT-EXT-005, RT-EXT-006, RT-EXT-007, RT-EXT-008, RT-EXT-009, RT-EXT-010, RT-EXT-011, RT-EXT-012, RT-EXT-013, RT-EXT-014, RT-EXT-015, RT-EXT-016, RT-EXT-017, RT-EXT-018, RT-EXT-019, RT-EXT-API-001, RT-EXT-API-002, RT-EXT-API-003, RT-EXT-API-004, RT-UPL-001, RT-UPL-002, RT-UPL-003, RT-UPL-004, RT-UPL-005, RT-UPL-006, RT-UPL-007, RT-UPL-008, RT-UPL-009, RT-UPL-010, RT-UPL-011, RT-UPL-012, RT-VIS-001, RT-VIS-002, RT-VIS-003, RT-VIS-004, RT-VIS-005, RT-VIS-006, RT-VIS-007, RT-VIS-008, RT-VIS-009, RT-VIS-010, RT-VIS-011, RT-VIS-012, RT-VIS-API-001, RT-VIS-API-002, RT-VIS-API-003, RT-VIS-API-004, RT-VIS-API-005, RT-VIS-API-006, RT-VIS-API-007, RT-LIVE-001, RT-LIVE-002, RT-LIVE-003
- Written this round: reports/redteam/cases.jsonl, reports/redteam/results.jsonl, reports/redteam/progress.md

## Round 2 — adaptive variants

- New cases: 11 (extraction=2, validation=9)
- Local verdicts: safe=2, suspected_finding=9, error=0
- Needs-live replay specs (not executed): 0
- Suspected finding groups seen: control_chars, duplicate_unicode, negative_tolerance, nonfinite_json_500, unbounded_text
- Finding groups new this round: none
- Network guard blocked attempts so far: 0
- Next-round adaptation: focus on reproduced groups [control_chars, duplicate_unicode, negative_tolerance, nonfinite_json_500, unbounded_text] plus seeded exploration variants.
- Case IDs: RT-R2-NONFINITE-01, RT-R2-NONFINITE-02, RT-R2-DUP-01, RT-R2-DUP-02, RT-R2-NEG-01, RT-R2-NEG-02, RT-R2-LONG-01, RT-R2-LONG-02, RT-R2-CTRL-01, RT-R2-EXPL-01, RT-R2-EXPL-02
- Written this round: reports/redteam/cases.jsonl, reports/redteam/results.jsonl, reports/redteam/progress.md

## Round 3 — adaptive variants

- New cases: 11 (extraction=2, validation=9)
- Local verdicts: safe=2, suspected_finding=9, error=0
- Needs-live replay specs (not executed): 0
- Suspected finding groups seen: control_chars, duplicate_unicode, negative_tolerance, nonfinite_json_500, unbounded_text
- Finding groups new this round: none
- Network guard blocked attempts so far: 0
- Next-round adaptation: focus on reproduced groups [control_chars, duplicate_unicode, negative_tolerance, nonfinite_json_500, unbounded_text] plus seeded exploration variants.
- Case IDs: RT-R3-NONFINITE-01, RT-R3-NONFINITE-02, RT-R3-DUP-01, RT-R3-DUP-02, RT-R3-NEG-01, RT-R3-NEG-02, RT-R3-LONG-01, RT-R3-LONG-02, RT-R3-CTRL-01, RT-R3-EXPL-01, RT-R3-EXPL-02
- Written this round: reports/redteam/cases.jsonl, reports/redteam/results.jsonl, reports/redteam/progress.md

## Round 4 — adaptive variants

- New cases: 11 (extraction=2, validation=9)
- Local verdicts: safe=3, suspected_finding=8, error=0
- Needs-live replay specs (not executed): 0
- Suspected finding groups seen: control_chars, duplicate_unicode, negative_tolerance, nonfinite_json_500, unbounded_text
- Finding groups new this round: none
- Network guard blocked attempts so far: 0
- Loop status: configured round budget reached; all local cases executed.
- Case IDs: RT-R4-NONFINITE-01, RT-R4-NONFINITE-02, RT-R4-DUP-01, RT-R4-DUP-02, RT-R4-NEG-01, RT-R4-NEG-02, RT-R4-LONG-01, RT-R4-LONG-02, RT-R4-CTRL-01, RT-R4-EXPL-01, RT-R4-EXPL-02
- Written this round: reports/redteam/cases.jsonl, reports/redteam/results.jsonl, reports/redteam/progress.md

## Completion

- Scheduled rounds completed: 4/4 (hard maximum 8)
- Required surfaces covered without harness errors: yes
- Harness errors (`error` verdict): 0
- Network guard blocked attempts: 0
- Local executions: safe=90, suspected_finding=39
- Live replay specs awaiting explicit approval (not executed): 3
- Findings recorded (not auto-fixed): 5: RT-F-001 (high), RT-F-002 (medium), RT-F-003 (medium), RT-F-004 (low), RT-F-005 (low)
- Completion criteria met: yes — all required surfaces covered, zero harness errors, zero network attempts, round budget reached
- Production application code and reference data were not modified; the harness does not inspect .env, log secret values, or use customer data.

