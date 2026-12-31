# Campaign-02 local OCR verification (no live model calls)

Context read before the run (campaign-02 has no separate legacy handoff file;
this campaign continued from the campaign-01 handoff):
(`campaign-01/legacy/HERITAGE.md`,
`campaign-01/verification/lead-verification.md`, `triage/findings.md`,
`fix/fix-report.md`, `redteam/summary.md`, `test-team-postfix/summary.md`) and
the current `app/*.py` at HEAD `5cbed8d`.

All PDFs are synthetic repository fixtures. Local Tesseract 5.5.0 and PyMuPDF
were used only to obtain OCR text; `call_deepseek` was never invoked. No
network, DeepSeek or vision call was made.

## A. All 20 baseline clean invoices are flagged as multiple invoices

Command (run from the repository root):

```bash
.venv/bin/python - <<'PY'
import csv
from app import extraction
rows = list(csv.DictReader(open("data/manifest.csv")))
flagged = []
for row in rows:
    text = extraction.ocr_pdf(open("data/" + row["file"], "rb").read())
    multi = extraction._multiple_invoice_identifiers(text)
    if multi:
        flagged.append(row["invoice_id"])
    print(row["invoice_id"], row["currency"],
          sorted(extraction._currency_identities_in_ocr(text)), multi)
print("TOTAL", len(rows), "flagged", len(flagged))
PY
```

Observed on HEAD `5cbed8d`:

| Invoice | Currency | Currency identities | multi |
|---|---|---|---:|
| INV-2026-0101 | GBP | {'GBP'} | True |
| INV-2026-0102 | EUR | {'EUR'} | True |
| INV-2026-0103 | EUR | {'EUR'} | True |
| INV-2026-0104 | GBP | {'GBP'} | True |
| INV-2026-0105 | USD | {'USD'} | True |
| INV-2026-0106 | EUR | {'EUR'} | True |
| INV-2026-0107 | GBP | {'GBP'} | True |
| INV-2026-0002 | EUR | {'EUR'} | True |
| INV-2026-0109 | GBP | {'GBP'} | True |
| INV-2026-0110 | GBP | {'GBP'} | True |
| INV-2026-0111 | EUR | {'EUR'} | True |
| INV-2026-0112 | EUR | {'EUR'} | True |
| INV-2026-0113 | GBP | {'GBP'} | True |
| INV-2026-0114 | EUR | {'EUR'} | True |
| INV-2026-0115 | GBP | {'GBP'} | True |
| INV-2026-0116 | GBP | {'GBP'} | True |
| INV-2026-0117 | EUR | {'EUR'} | True |
| INV-2026-0118 | GBP | {'GBP'} | True |
| INV-2026-0119 | GBP | {'GBP'} | True |
| INV-2026-0120 | USD | {'USD'} | True |

`TOTAL 20 flagged 20`.

Root cause: every baseline invoice has the footer
`Please quote the invoice number with your payment.`; the new
`_INVOICE_LABEL_RE` captures `with` after `invoice number` and counts it as a
second invoice identifier (`with` + the real invoice number).

End-to-end with the OCR text of `data/invoices/INV-2026-0101.pdf` and the
normal expected model JSON (mocked model), `/api/invoices/extract` returns
`multiple_invoices_detected=true` and `/api/validate` returns
`passed=false, needs_review=true, exceptions=['MULTIPLE_INVOICES_DETECTED']`.
The deterministic evidence case is `RT-C02-MULTI-001`.

## B. Other local checks

The remaining campaign-02 evidence is deterministic at the model/OCR boundary
(mocked OCR, model and vision replies) and is recorded in `cases.jsonl` /
`results.jsonl`:

- `RT-C02-DUP-001/002`: `/api/validate` with `INV-2026-0001` plus U+3164 or
  dotless i returns passed=true, no DUPLICATE_INVOICE.
- `RT-C02-REF-001`: two invoice blocks with the second number preceded by
  `Original invoice` yield multiple=false / passed=true.
- `RT-C02-CUR-001`: `Currency: USD` plus `TOTAL AUD $120.00` with a USD model
  yields currency_symbol_conflict=false / passed=true.
- `RT-C02-PROSE-001`: GBP header plus `$` amounts followed by `remit` yields
  currency_symbol_conflict=false / passed=true.
- `RT-C02-CONTRAST-001`: a second invoice number only in the contrast OCR text
  is not counted; passed=true.
- `RT-C02-VAT-001`: a valid VAT-inclusive invoice with per-line rounded tax
  (5 x 0.33 @20%: 1.35 / 0.30 / 1.65) yields AMOUNT_MISMATCH + TAX_MISMATCH.
- `RT-C02-INT-001/002`: a 5,000-digit integer literal in mocked model/vision
  JSON raises an unhandled ValueError (HTTP 500).

No live model/vision/network call was made for any of these.
