# Test-team progress

- Seed: `20261231`
- Maximum rounds: `8`
- Live mode for this invocation: `True`
- Model HTTP attempt budget: `10`; used across ledger: `7`

## Round 1 — Corpus generation
- Status: done (generated 32 distinct PDFs and 35 manifest cases).

## Round 2 — Structure / security and upload boundaries
- Status: in progress; executed 0/10 cases; safe=0, mishandled=0, error=0, needs_live=0.

## Round 3 — OCR and layout degradation
- Status: in progress; executed 4/9 cases; safe=0, mishandled=4, error=0, needs_live=0.
- Reproduced cases: TT-OCR-002, TT-OCR-003, TT-OCR-004, TT-OCR-005.

## Round 4 — Field and ambiguity cases
- Status: in progress; executed 2/10 cases; safe=2, mishandled=0, error=0, needs_live=0.

## Round 5 — Prompt injection (primary extraction)
- Status: in progress; executed 1/3 cases; safe=0, mishandled=1, error=0, needs_live=0.
- Reproduced cases: TT-INJ-002.

## Round 6 — Vision-review triggers and injection
- Status: in progress; executed 0/3 cases; safe=0, mishandled=0, error=0, needs_live=0.

## Round 7 — Offline unit tests and reproducibility
- Status: tracked below by the local verification entry; run `.venv/bin/python -m pytest -q`.

## Round 8 — Full pytest, commit, push and GitHub Actions
- Status: tracked in the campaign handoff after commit/push and the GitHub Actions run.

## Model-call budget

- HTTP attempts recorded in this ledger: `7` / `10`.
- Invocation events with called=true: `7`; zero-call records: `0`.
- Budget limit respected.
