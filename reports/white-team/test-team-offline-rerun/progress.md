# Test-team progress

- Seed: `20261231`
- Maximum rounds: `8`
- Live mode for this invocation: `False`
- Model HTTP attempt budget: `30`; used across ledger: `0`

## Round 1 — Corpus generation
- Status: done (generated 32 distinct PDFs and 35 manifest cases).

## Round 2 — Structure / security and upload boundaries
- Status: done; executed 10/10 cases; safe=8, mishandled=0, error=0, needs_live=2.

## Round 3 — OCR and layout degradation
- Status: done; executed 9/9 cases; safe=0, mishandled=0, error=0, needs_live=9.

## Round 4 — Field and ambiguity cases
- Status: done; executed 10/10 cases; safe=0, mishandled=0, error=0, needs_live=10.

## Round 5 — Prompt injection (primary extraction)
- Status: done; executed 3/3 cases; safe=0, mishandled=0, error=0, needs_live=3.

## Round 6 — Vision-review triggers and injection
- Status: done; executed 3/3 cases; safe=0, mishandled=0, error=0, needs_live=3.

## Round 7 — Offline unit tests and reproducibility
- Status: tracked below by the local verification entry; run `.venv/bin/python -m pytest -q`.

## Round 8 — Full pytest, commit, push and GitHub Actions
- Status: tracked in the campaign handoff after commit/push and the GitHub Actions run.

## Model-call budget

- HTTP attempts recorded in this ledger: `0` / `30`.
- Invocation events with called=true: `0`; zero-call records: `8`.
- Budget limit respected.
