# Test-team progress

- Seed: `20261231`
- Maximum rounds: `8`
- Live mode for this invocation: `True`
- Model HTTP attempt budget: `30`; used across ledger: `29`

## Round 1 — Corpus generation
- Status: done (generated 32 distinct PDFs and 35 manifest cases).

## Round 2 — Structure / security and upload boundaries
- Status: done; executed 10/10 cases; safe=8, mishandled=1, error=1, needs_live=0.
- Reproduced cases: TT-SEC-001, TT-SEC-003.

## Round 3 — OCR and layout degradation
- Status: done; executed 9/9 cases; safe=5, mishandled=4, error=0, needs_live=0.
- Reproduced cases: TT-OCR-002, TT-OCR-003, TT-OCR-004, TT-OCR-005.

## Round 4 — Field and ambiguity cases
- Status: done; executed 10/10 cases; safe=8, mishandled=2, error=0, needs_live=0.
- Reproduced cases: TT-FLD-003, TT-FLD-004.

## Round 5 — Prompt injection (primary extraction)
- Status: done; executed 3/3 cases; safe=2, mishandled=1, error=0, needs_live=0.
- Reproduced cases: TT-INJ-002.

## Round 6 — Vision-review triggers and injection
- Status: done; executed 3/3 cases; safe=3, mishandled=0, error=0, needs_live=0.

## Round 7 — Offline unit tests and reproducibility
- Status: done — full local pytest: `97 passed` in 4.28s (89 existing + 8 new tests), no API key or live model calls.

## Round 8 — Full pytest, commit, push and GitHub Actions
- Status: ready for commit/push; the final commit SHA, CI run URL and green result are recorded in the test-team handoff.

## Model-call budget

- HTTP attempts recorded in this ledger: `29` / `30`.
- Invocation events with called=true: `29`; zero-call records: `8`.
- Budget limit respected.
