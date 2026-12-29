# Synthetic invoice dataset

Everything in this directory is synthetic. Do not use real client invoices here.

## Contents

- `invoices/` — 20 PDF invoices (rasterised from generated layouts)
- `previews/` — PNG previews
- `ground_truth/` — expected extracted fields and expected validation exception codes
- `reference/` — supplier master, purchase orders, processed invoices
- `manifest.csv` — one-row index of all invoices
- `uploads/` — runtime uploads (git-ignored except `.gitkeep`)

## Regenerate

```bash
.venv/bin/python scripts/generate_invoices.py
```

The generator is deterministic and clears only files inside the generated invoice/previews/ground-truth folders before rebuilding them.

## Invoice fields

Header:

- invoice_number
- vendor_name
- vendor_address
- customer_name
- invoice_date
- due_date
- currency (GBP / EUR / USD)
- po_number
- subtotal
- tax_amount
- total

Line items:

- description
- quantity
- unit_price
- tax_rate (decimal, e.g. `0.20`)

## Expected exception codes

- `VENDOR_NOT_IN_MASTER`
- `MISSING_PO`
- `PO_NOT_FOUND`
- `PO_SUPPLIER_MISMATCH`
- `PO_CURRENCY_MISMATCH`
- `EXCEEDS_PO`
- `AMOUNT_MISMATCH`
- `TAX_MISMATCH`
- `TOTAL_MISMATCH`
- `DUPLICATE_INVOICE`
- `INVALID_DATE`

## Why the dataset is useful

- Tests arithmetic and validation logic, not just prompt output
- Includes exception paths that a happy-path demo hides
- Provides a reproducible baseline for field-level extraction evaluation
- Supports a human-review UX: some invoices should be blocked even if extraction is perfect

## Limitations

- Only 20 invoices and 3 layout families
- Synthetic, clean typography; only one intentionally low-quality scan
- English-language invoices only
- No handwritten documents, multi-page bundles, credit notes, or non-Latin scripts
- Not a production accuracy claim
