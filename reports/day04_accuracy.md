# Invoice extraction — field-level accuracy (Day 4)

- Predictions: `reports/day03_extraction.json`
- Ground truth: `data/ground_truth` (`20` invoices)
- Model: deepseek-chat
- Dataset: 20 synthetic invoices (development set). These numbers are **not** a claim of production accuracy on real client invoices.

## Summary

| Metric | Value |
|---|---:|
| Invoices evaluated | 20 |
| Field checks | 380 |
| Correct | 380 |
| Failed | 0 |
| Overall field accuracy | 100.0% |

## Scoring rules

- Text fields: trimmed and internal whitespace collapsed; compared case-sensitively.
- Dates: parsed and compared as ISO dates (`18 November 2026` == `2026-11-18`).
- Currency: trimmed, compared case-insensitively (`gbp` == `GBP`).
- Amounts, quantities and tax rates: compared as `Decimal` values, so `210.0000` == `210.00` and `£1,050.00` == `1050.00`.
- Missing/empty values: a null or blank expected value matches a null or blank actual value.
- Line items: compared row by row in printed order; description, quantity, unit price and tax rate are scored separately. A missing or extra row counts every field in that row as failed.

## Header and amount fields

| Field | Correct | Total | Accuracy |
|---|---:|---:|---:|
| `invoice_number` | 20 | 20 | 100.0% |
| `vendor_name` | 20 | 20 | 100.0% |
| `vendor_address` | 20 | 20 | 100.0% |
| `customer_name` | 20 | 20 | 100.0% |
| `invoice_date` | 20 | 20 | 100.0% |
| `due_date` | 20 | 20 | 100.0% |
| `currency` | 20 | 20 | 100.0% |
| `po_number` | 20 | 20 | 100.0% |
| `subtotal` | 20 | 20 | 100.0% |
| `tax_amount` | 20 | 20 | 100.0% |
| `total` | 20 | 20 | 100.0% |

## Line-item fields

| Field | Correct | Total | Accuracy |
|---|---:|---:|---:|
| `description` | 40 | 40 | 100.0% |
| `quantity` | 40 | 40 | 100.0% |
| `unit_price` | 40 | 40 | 100.0% |
| `tax_rate` | 40 | 40 | 100.0% |

## Accuracy by invoice group

| Group | Invoices | Correct | Total | Accuracy |
|---|---:|---:|---:|---:|
| clean | 9 | 175 | 175 | 100.0% |
| anomalous | 11 | 205 | 205 | 100.0% |
| low_quality_scan | 1 | 19 | 19 | 100.0% |

Groups overlap: the low-quality scan invoice (`INV-2026-0120`) is also tagged `clean`. Accuracy is over all field checks for invoices in the group.

## Failures

No field-level failures: every field check matched the ground truth. The machine-readable failure list in `reports/day04_failures.json` is empty.

## Representation differences (not failures)

34 correct values were written in a different string form than the ground truth (for example trailing zeros on amounts). They count as correct under the numeric scoring rule and are listed in `reports/day04_failures.json` under `representation_differences`.

| Invoice | Field | Ground truth | Extracted |
|---|---|---|---|
| `INV-2026-0002` | `tax_amount` | `608.0000` | `608.00` |
| `INV-2026-0002` | `total` | `3808.0000` | `3808.00` |
| `INV-2026-0101` | `tax_amount` | `210.0000` | `210.00` |
| `INV-2026-0101` | `total` | `1260.0000` | `1260.00` |
| `INV-2026-0102` | `tax_amount` | `1178.0000` | `1178.00` |
| `INV-2026-0102` | `total` | `7378.0000` | `7378.00` |
| `INV-2026-0103` | `tax_amount` | `420.0000` | `420.00` |
| `INV-2026-0103` | `total` | `2520.0000` | `2520.00` |
| `INV-2026-0104` | `tax_amount` | `540.0000` | `540.00` |
| `INV-2026-0104` | `total` | `3240.0000` | `3240.00` |

…and 24 more in `reports/day04_failures.json`.

## Reproduce

```bash
.venv/bin/python scripts/run_extraction.py      # regenerate predictions (needs Tesseract + DEEPSEEK_API_KEY)
.venv/bin/python scripts/evaluate_extraction.py # compare against data/ground_truth/*.json
.venv/bin/python -m pytest -q                   # tests, no network or API key needed
```

See `docs/eval.md` for the full evaluation protocol and caveats.
