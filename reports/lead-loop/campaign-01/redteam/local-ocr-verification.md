# Campaign-01 local OCR verification (no live model calls)

Heritage: run after reading `reports/lead-loop/campaign-01/legacy/HERITAGE.md`.

These two checks use the real local Tesseract binary (5.5.0) and PyMuPDF to
build synthetic PDFs in memory. Only `call_deepseek` is replaced with a local
JSON fake; no network, DeepSeek or vision call is made. They corroborate the
two evidence cases `RT-C01-MULTI-001` and `RT-C01-CONTRAST-001` in
`cases.jsonl`, which use mocked OCR strings for determinism.

## A. Two invoice numbers merge into one regex match

The synthetic PDF prints, on one page:

```
INVOICE INV-2026-0101
PAGE ONE
INVOICE INV-2026-0102
Currency GBP
TOTAL 120.00
```

Local Tesseract OCR returns:

```
INVOICE INV-2026-0101
PAGE ONE

INVOICE INV-2026-0102
Currency GBP

TOTAL 120.00
```

Observed on the current code:

```
_INVOICE_ID_RE.findall(text) -> ['INV-2026-0101\nPAGE ONE\n\nINVOICE INV-2026-0102\nCurrency GBP\n\nTOTAL 120']
_multiple_invoice_identifiers(text) -> False
```

The greedy identifier tail consumes the words and the second invoice number, so
the new `MULTIPLE_INVOICES_DETECTED` control does not fire for a real
two-invoice PDF rendered by the local OCR stack.

## B. Fully faint currency markers: primary OCR has no identity, contrast OCR does

A synthetic one-page PDF has all currency markers (both the `Currency: EUR`
header and every `$` amount prefix) drawn in gray 0.72, while the rest of the
invoice text is black. Local OCR gives:

```
primary currency identities: set()
contrast currency identities: {'USD', 'EUR'}
conflict if contrast were used: True
```

Then `extract_invoice_with_text` is called with the real local OCR and a local
`call_deepseek` fake returning the clean GBP extraction (synthetic, no model):

```
extracted currency: GBP
currency_symbol_conflict: False
validation passed: True needs_review: False exceptions: []
```

The contrast pass would have seen the EUR/USD markers and produced
`CURRENCY_SYMBOL_CONFLICT`, but `extract_invoice_with_text` only calls
`_contrast_ocr_text` when the primary OCR already contains a recognized
currency identity. This is evidence case `RT-C01-CONTRAST-001`.

## Reproduce

From the repository root, the two checks are reproduced by the inline Python
shown in the campaign work log (they construct the PDFs with `pymupdf` and call
`app.extraction.ocr_pdf` / `_contrast_ocr_text` / `_multiple_invoice_identifiers`
directly). The deterministic 5-round cases do not require Tesseract; the
README's default-harness rule that Tesseract is optional still holds.
