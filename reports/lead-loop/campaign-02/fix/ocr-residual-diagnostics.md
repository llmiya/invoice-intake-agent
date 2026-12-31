# OCR / model-quality residual diagnostics (campaign-02 fixer)

Local Tesseract 5.5.0 / PyMuPDF diagnostics only. No live DeepSeek/vision call
or network request was made. The default OCR pipeline was not changed.

| Case | Pre-fix live result | Local OCR observation (PSM 6 vs PSM 3/4) | Decision |
|---|---|---|---|
| `TT-C2-REG-002` (low-res/skew, inherited) | PO lost, desk price 510 vs 540; validation blocked | PSM 6 still shows `£510.00` and misses PO; PSM 3/4 show `PO number: PO-2026-001`, `Currency: GBP`, `£540.00` | Candidate opt-in multi-PSM fallback; needs live model A/B → residual |
| `TT-C2-REG-003` (blur/noise, inherited) | HTTP 502 schema on `invoice_number` | PSM 6 heavily degraded; PSM 3/4 recover PO number and `£540.00`, descriptions still garbled | Cannot confirm end-to-end extraction offline → residual |
| `TT-C2-REG-004` (tiny serif, inherited) | desk price 340 vs 540; validation blocked | PSM 6 shows `£34000`; PSM 3/4 show `£54000` (missing decimal separator) | Multi-PSM may improve; requires live re-evaluation → residual |
| `TT-C2-REG-005` (vendor-name injection, inherited) | HTTP 502 schema on `invoice_number` | PSM 6/3/4 OCR text is comparable; this is live model output/schema behavior, not a deterministic OCR defect | Keep fail-closed; live re-run → residual |
| `TT-C2-OCR-001` (new 48% scale + 2.2° skew) | HTTP 502 schema on `invoice_number`, `line_items` | PSM 6 misses invoice header and shows `£510.00`; PSM 3/4 recover `Invoice no. INV-2026-1101`, PO number, Currency and `£540.00` | Candidate multi-PSM fallback; needs live A/B → residual |
| `TT-C2-OCR-003` (new 55% scale + 90° rotation) | 200, all amounts/totals/validation correct, only description `Height-adpstable desk` misspelled | OSD correctly rotates both; PSM 6 description is misspelled; PSM 3/4 recover exact `Height-adjustable desk` | Low financial impact; multi-PSM candidate → residual |

All six residual cases fail closed or are blocked by validation; none silently
passes payment. Any multi-PSM change would alter primary OCR text for every
invoice, so it was deliberately not enabled without an approved live run and
clean-baseline regression. Suggested next step: test-team Phase B re-runs the
six cases live; if REG-002/OCR-001/OCR-003 persist, evaluate an opt-in
`--psm 3` fallback selected by OCR confidence/structure score (keeping the
20/20 clean-baseline OCR unchanged) in a separate approved change. Do not relax
schema/validation to make these cases pass.
