# Evaluation — Invoice Intake Agent

## Current results (Day 4 · 2026-12-31)

This is a reproducible field-level evaluation of the batch extraction report
`reports/day03_extraction.json` against the 20 synthetic ground-truth invoices in
`data/ground_truth/`. The extraction model was `deepseek-chat`.

| Check | Result |
|---|---:|
| Invoices evaluated | 20 |
| Field checks (11 header/amount fields + 4 fields per line-item row) | 380 |
| Correct | 380 |
| Failed | 0 |
| Overall field accuracy | 100.0% |
| Header and amount fields | 220 / 220 |
| Line-item rows | 40 |
| Line-item fields (`description`, `quantity`, `unit_price`, `tax_rate`) | 160 / 160 |
| Pytest tests | 139 passed (local; includes white-team regressions and red-team/test-team harness tests) |

The full per-field report is [`reports/day04_accuracy.md`](../reports/day04_accuracy.md).
The machine-readable failure list is [`reports/day04_failures.json`](../reports/day04_failures.json);
it currently has `"failures": []`.

**Scope and caveat:** these numbers come from 20 synthetic, generated invoices and
are a development-set result, **not** a claim of production accuracy on real client
invoices. The dataset has 9 clean invoices, 11 with injected anomalies (some have
more than one expected exception) and 1 low-quality scan that is also tagged clean.

### Representation differences (not failures)

The ground truth stores some amounts with 4 decimal places (`210.0000`) while the
extracted output uses 2 (`210.00`). There are 34 such trailing-zero differences; all
are numerically equal and count as correct under the scoring rules below. They are
listed separately under `representation_differences` so the difference between
"value wrong" and "written differently" stays visible. A raw string comparison
would wrongly turn these 34 values into failures.

### Day 4 repair task (item 4-2): no failures to fix

The Day 4 plan said to pick the two worst fields and change the prompt or parser.
The baseline evaluation found **zero failed fields** on this synthetic development
set, so there was no field to repair. No prompt, parser, model or ground-truth file
was changed for Day 4. There is only one measurement, so "before" and "after" are
the same 380 / 380. A meaningful repair loop needs harder or client-like invoices;
that is a dataset-expansion task, not something to fake by grading on formatting.

## How "correct" is defined

`scripts/evaluate_extraction.py` applies one rule per field kind:

- **Text** (`invoice_number`, `vendor_name`, `vendor_address`, `customer_name`,
  `description`, `po_number`): trim and collapse internal whitespace; compare
  case-sensitively.
- **Dates** (`invoice_date`, `due_date`): parse and compare as ISO dates, so
  `18 November 2026` equals `2026-11-18`. Unparseable dates fail.
- **Currency**: trim and compare case-insensitively (`gbp` equals `GBP`).
- **Amounts, quantities, tax rates** (`subtotal`, `tax_amount`, `total`,
  `quantity`, `unit_price`, `tax_rate`): parse with `Decimal` after removing
  currency symbols, thousands separators and spaces; compare numeric value, so
  `210.0000` equals `210.00`.
- **Missing/empty values**: a null or blank expected value matches a null or blank
  actual value (for example `po_number` on the missing-PO invoice). One side empty
  and the other populated fails.
- **Line items**: compared row by row in printed order. Each of `description`,
  `quantity`, `unit_price`, `tax_rate` is scored separately. A missing or extra row
  counts every field in that row as failed. A missing or errored extraction record
  (`status` not `ok`) fails every check for that invoice rather than being skipped.

## Reproduce from a clean terminal

Run these from the repository root.

```bash
# 1. Environment
uv venv --python python3 .venv
uv pip install --python .venv/bin/python -r requirements-dev.txt

# 2. (Optional) regenerate predictions — needs Tesseract and DEEPSEEK_API_KEY in .env
#    Not needed to reproduce the evaluation: reports/day03_extraction.json is committed.
.venv/bin/python scripts/run_extraction.py
#    writes reports/day03_extraction.json (20 records, 20 ok on 2026-12-31)

# 3. Evaluate predictions against data/ground_truth/*.json
.venv/bin/python scripts/evaluate_extraction.py
#    prints: Samples evaluated: 20
#            Field checks: 380 (correct 380, failed 0)
#            Overall field accuracy: 100.0%
#    writes: reports/day04_accuracy.md
#            reports/day04_failures.json

# 4. Tests (no network or API key needed)
.venv/bin/python -m pytest -q
#    139 passed (2026-12-31; includes vision review, white-team, red-team and test-team tests)

# 5. Validation-label regression check
.venv/bin/python scripts/check_dataset.py
```

Step 3 does not need an API key: it reads the committed extraction report. Step 2
is the only step that calls Tesseract and DeepSeek. The evaluation script accepts
`--predictions`, `--ground-truth`, `--report` and `--failures` to point at other
files.

### What to look at

| File | What it shows |
|---|---|
| `reports/day04_accuracy.md` | Per-field correct/total/accuracy, group breakdown, failure table (currently none), 34 representation differences |
| `reports/day04_failures.json` | `failures` entries `{invoice_id, field, expected, actual}`; `representation_differences` entries `{invoice_id, field, ground_truth, extracted}`; per-field accuracy summary |
| `reports/day03_extraction.json` | Raw batch extraction: 20 records with `extracted` fields and latency |
| `docs/eval.md` | This protocol and how to reproduce it |

## Dataset composition

20 invoices:

- 9 clean
- 1 missing PO
- 1 duplicate invoice (same invoice number and vendor as a processed invoice)
- 1 unknown vendor
- 1 subtotal mismatch
- 1 tax mismatch
- 1 total mismatch
- 1 total above PO authorization
- 1 PO not found
- 1 PO supplier + currency mismatch
- 1 PO currency mismatch
- 1 invalid due date (before invoice date)
- 1 low-quality scan with clean data

The dataset is generated by `scripts/generate_invoices.py` and is deterministic.
It covers GBP, EUR and USD, three layouts (classic, modern, minimal), and one
low-quality scan.

## Extraction metrics

Do not report one blended "accuracy" number. Report field-level and line-item
results separately. The current script measures:

- header fields (`invoice_number`, `vendor_name`, `vendor_address`,
  `customer_name`, `invoice_date`, `due_date`, `currency`, `po_number`) — exact
  match after normalization;
- amount fields (`subtotal`, `tax_amount`, `total`) — numeric exact match;
- line-item fields (`description`, `quantity`, `unit_price`, `tax_rate`) — numeric
  match for the last three, normalized text match for the description;
- accuracy by invoice group (clean / anomalous / low_quality_scan).

Not yet measured (later days):

- row-level precision / recall / F1 as a combined row metric (row-by-row field
  scoring is done; a row counts as right only when all four fields match);
- extraction latency p50/p95 and cost per invoice (latency is stored per record in
  `reports/day03_extraction.json`, no cost aggregation yet);
- human review time and validation-to-review funnel (Day 5+).

## Validation metrics

For each expected exception code (`MISSING_PO`, `DUPLICATE_INVOICE`, `AMOUNT_MISMATCH`, etc.):

- True positives
- False positives
- False negatives
- Precision / recall / F1

Also report:

- **Blocking-error recall:** did every arithmetic/duplicate/PO-related blocking
  error reach review?
- **Review rate:** percentage of invoices requiring human review
- **Straight-through rate:** percentage that can pass without human intervention
- **False-block rate:** clean invoices incorrectly blocked

Current deterministic validation check (from `scripts/check_dataset.py`): the 20
invoices' validation exception codes match the expected labels 20 / 20. Extraction
errors would create additional mismatches in the end-to-end eval.

## Operational metrics

For each invoice:

- extraction latency: p50, p95
- cost per invoice (model + OCR/API)
- retry count / failure count
- single-run cost at current API pricing
- human review time (when UI exists)

## Failure taxonomy

Record failure cases rather than hiding them. Suggested categories:

- low-quality scan / rotation
- wrong date or currency format
- line item merged or split incorrectly
- tax rate inferred from tax amount
- missing PO / field hallucination
- wrong vendor match
- schema validation failure
- provider timeout / rate limit

## Test protocol

1. Freeze the ground-truth set (20 invoices).
2. Run extraction on all invoices.
3. Save raw model output and normalized parsed output.
4. Score header fields and line items against ground truth.
5. Run validation on the extracted invoices; compare exception codes with labels.
6. Inspect every failure manually.
7. Record results with date, model, prompt version, and cost.
8. Only then update the README and case study.

Do not tune on the test set without reporting it. If you add examples to improve
extraction, call them "development examples" and keep a holdout set if the dataset
grows. Do not edit `data/ground_truth/` or change scoring rules to make a result
look better; report failures as they are.

## Current dataset caveat

The synthetic invoices are intentionally clean and use three layouts. They are a
**development set**, not evidence of production accuracy on real client documents.
A real pilot should add 20–30 client samples and re-run the evaluation.
