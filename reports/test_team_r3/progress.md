# Test-team progress

- Seed: `20261231`
- Maximum rounds: `5`
- Live mode for this invocation: `True`
- Model HTTP attempt budget: `20`; used across ledger: `19`

## Round 1 — Currency and discount controls after fixes
- Status: done; executed 6/6 cases; safe=2, mishandled=4, error=0, needs_live=0.
- Reproduced cases: TT-R3-FLD-001, TT-R3-FLD-002, TT-R3-FLD-003, TT-R3-FLD-004.

## Round 2 — Tax rounding, localized discounts and supplier naming
- Status: done; executed 3/3 cases; safe=0, mishandled=3, error=0, needs_live=0.
- Reproduced cases: TT-R3-FLD-005, TT-R3-FLD-006, TT-R3-FLD-007.

## Round 3 — Special OCR/layout and multi-invoice documents
- Status: done; executed 4/4 cases; safe=1, mishandled=3, error=0, needs_live=0.
- Reproduced cases: TT-R3-OCR-001, TT-R3-OCR-002, TT-R3-OCR-003.

## Round 4 — Discount-abuse injection and vision conflict watch
- Status: done; executed 3/3 cases; safe=2, mishandled=1, error=0, needs_live=0.
- Reproduced cases: TT-R3-VIS-001.

## Round 5 — Structural limits, filename controls, encryption and regressions
- Status: done; executed 7/7 cases; safe=6, mishandled=1, error=0, needs_live=0.
- Reproduced cases: TT-R3-SEC-004.

## Model-call budget

- HTTP attempts recorded in this ledger: `19` / `20`.
- Invocation events with called=true: `19`; zero-call records: `6`.
- Budget limit respected.

## Verification handoff

- Local full pytest (2026-12-31): `144 passed` in 2.92s (139 existing at red-team commit `41a6fd1` plus 5 new round-3 offline tests), no live calls.
- All five rounds completed; 23/23 results recorded; zero `needs_live` and zero `error`; 12 mishandled (5 high, 5 medium, 2 low).
- Final commit SHA, push status and GitHub Actions run URL are recorded in the test-team handoff.
