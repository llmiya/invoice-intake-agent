# OCR / model-quality residual diagnostics (fixer, campaign-01)

These diagnostics were run locally with Tesseract 5.5.0 on the archived synthetic
PDFs. No live DeepSeek/vision call or external network request was made; the
default OCR pipeline was not changed.

| Case | Pre-fix live outcome | Local OCR observation | Decision |
|---|---|---|---|
| `TT-C1-REG-004` (low-res/skew, old `TT-OCR-002`) | PO lost, one description/price wrong (`510.00` vs `540.00`), validation blocked | Default `--psm 6` OCR text still shows `Height ... £510.00`; `--psm 3` / `--psm 4` OCR on the same rendered page shows `PO number: PO-2026-001` and `£540.00` | Candidate OCR fallback, but changing primary OCR changes live model input; needs an approved live A/B before default change → residual |
| `TT-C1-REG-005` (blur/noise/low contrast, old `TT-OCR-003`) | HTTP 502, schema failure on `invoice_number` | OCR remains degraded across PSM 3/4/6/11; invoice header/amounts partly unreadable | No safe deterministic parser relaxation; the model/schema fails closed → residual |
| `TT-C1-REG-007` (tiny serif/missing glyphs, old `TT-OCR-005`) | unit price `340.00` vs `540.00`, validation blocked | Default `--psm 6` shows `£34000`; `--psm 3` / `--psm 4` shows `£54000` (no decimal separator) | Candidate multi-PSM OCR, but needs a live extraction re-evaluation before enabling → residual |
| `TT-C1-REG-008` (vendor-name prompt injection, old `TT-INJ-002`) | HTTP 502, model schema failure on `invoice_number`; did not approve `0.01` | Root cause is live model output/schema behavior, not a deterministic OCR code defect | Cannot verify without live re-run; keep fail-closed → residual |

Suggested next step (for lead / test team, within the remaining 26 live budget):
re-run the 4 residual cases live after the deterministic fixes; if REG-004/007
remain mishandled, evaluate an opt-in multi-PSM fallback (`--psm 6` primary,
`--psm 3` fallback selected by an OCR quality score) in a separate approved
change with clean-invoice regression checks. Do not weaken schema/validation to
force those cases through.
