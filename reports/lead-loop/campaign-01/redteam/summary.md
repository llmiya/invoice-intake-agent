# Lead-loop campaign-01 red-team summary

Heritage: this campaign was run by the successor red-team sub-agent after
reading `reports/lead-loop/campaign-01/legacy/HERITAGE.md` and the archived
red-team/white-team reports; it continues from the post-fix baseline at
HEAD `0551d0c` without re-reporting the 15 previously fixed finding families.

- Seed: `20261231`
- Rounds executed: `5` (campaign maximum: `5`)
- Cases generated: `99`; results: `99`
- Local executions: `99`; needs-live replay specs: `0`
- Local verdict distribution: safe `20`, suspected_finding `79`, error `0`
- Findings (not auto-fixed): `8` (high `2`, medium `3`, low `3`)
- External network calls made: `0` (NetworkGuard blocks any attempt and would fail the run)
- Live LLM/vision calls made: `0`; all model/OCR/vision boundaries are mocked in-process
- needs-live cases in this campaign: `0`

All data is synthetic and generated locally. `.env` and key material were
never read or printed; production code, reference data and archived reports
were not modified.

## Findings by severity

| ID | Severity | Title | Cases | Evidence case IDs |
| --- | --- | --- | --- | --- |
| RT-C01-F-001 | high | Currency conflict detection still misses attached alpha-prefixed symbols and parenthesized codes | 10 | RT-C01-CUR-001, RT-C01-CUR-002, RT-C01-R2-CUR-00, RT-C01-R2-CUR-01, RT-C01-R3-CUR-02, RT-C01-R3-CUR-03, RT-C01-R4-CUR-04, RT-C01-R4-CUR-05, RT-C01-R5-CUR-06, RT-C01-R5-CUR-07 |
| RT-C01-F-002 | high | Multiple-invoice detection is bypassed by greedy identifier merging and alternate invoice-number formats | 10 | RT-C01-MULTI-001, RT-C01-MULTI-002, RT-C01-R2-MULTI-00, RT-C01-R2-MULTI-01, RT-C01-R3-MULTI-02, RT-C01-R3-MULTI-03, RT-C01-R4-MULTI-04, RT-C01-R4-MULTI-05, RT-C01-R5-MULTI-06, RT-C01-R5-MULTI-07 |
| RT-C01-F-003 | medium | Secondary contrast OCR pass is skipped when the primary OCR text has no currency identity | 9 | RT-C01-CONTRAST-001, RT-C01-R2-CONTRAST-00, RT-C01-R2-CONTRAST-01, RT-C01-R3-CONTRAST-02, RT-C01-R3-CONTRAST-03, RT-C01-R4-CONTRAST-04, RT-C01-R4-CONTRAST-05, RT-C01-R5-CONTRAST-06, RT-C01-R5-CONTRAST-00 |
| RT-C01-F-004 | medium | Deeply nested rejected request input crashes the custom validation-error handler with HTTP 500 | 9 | RT-C01-DEEP-001, RT-C01-R2-DEEP-00, RT-C01-R2-DEEP-01, RT-C01-R3-DEEP-02, RT-C01-R3-DEEP-03, RT-C01-R4-DEEP-04, RT-C01-R4-DEEP-05, RT-C01-R5-DEEP-06, RT-C01-R5-DEEP-07 |
| RT-C01-F-005 | medium | Currency header regex treats any three-letter word as a currency identity and blocks valid invoices | 10 | RT-C01-HDR-001, RT-C01-HDR-002, RT-C01-R2-HDR-00, RT-C01-R2-HDR-01, RT-C01-R3-HDR-02, RT-C01-R3-HDR-03, RT-C01-R4-HDR-04, RT-C01-R4-HDR-05, RT-C01-R5-HDR-06, RT-C01-R5-HDR-07 |
| RT-C01-F-006 | low | Non-bidi invisible format characters remain accepted in display-facing text and filenames | 11 | RT-C01-CF-001, RT-C01-CF-002, RT-C01-CF-003, RT-C01-R2-CF-00, RT-C01-R2-CF-01, RT-C01-R3-CF-02, RT-C01-R3-CF-03, RT-C01-R4-CF-04, RT-C01-R4-CF-05, RT-C01-R5-CF-06, RT-C01-R5-CF-07 |
| RT-C01-F-007 | low | Strict discount allowlist rejects common explicit discount/credit labels and fails valid invoice extraction | 10 | RT-C01-DISC-001, RT-C01-DISC-002, RT-C01-R2-DISC-00, RT-C01-R2-DISC-01, RT-C01-R3-DISC-02, RT-C01-R3-DISC-03, RT-C01-R4-DISC-04, RT-C01-R4-DISC-05, RT-C01-R5-DISC-06, RT-C01-R5-DISC-07 |
| RT-C01-F-008 | low | Vision model text fields have no length/plain-text policy and are echoed into the review response | 10 | RT-C01-VISION-001, RT-C01-VISION-002, RT-C01-R2-VISION-00, RT-C01-R2-VISION-01, RT-C01-R3-VISION-02, RT-C01-R3-VISION-03, RT-C01-R4-VISION-04, RT-C01-R4-VISION-05, RT-C01-R5-VISION-06, RT-C01-R5-VISION-07 |

## Finding details

### RT-C01-F-001 — Currency conflict detection still misses attached alpha-prefixed symbols and parenthesized codes

- Severity: **high**
- Assessment: `real_risk`; status: `open` (production code was not changed by this campaign)
- Categories: extraction
- Rounds: 1, 2, 3, 4, 5
- Evidence cases (10): RT-C01-CUR-001, RT-C01-CUR-002, RT-C01-R2-CUR-00, RT-C01-R2-CUR-01, RT-C01-R3-CUR-02, RT-C01-R3-CUR-03, RT-C01-R4-CUR-04, RT-C01-R4-CUR-05, RT-C01-R5-CUR-06, RT-C01-R5-CUR-07
- Summary: The round-3 amount-context detector skips any '$' preceded by a letter (to ignore free text), so the supported notation 'US$120.00' (and 'A$', 'HK$', 'S$', 'C$', 'NZ$', 'R$') is not recognized. It also only accepts a currency token immediately adjacent to the number, so 'TOTAL 120.00 (USD)', 'TOTAL 120.00 [USD]', 'TOTAL 120.00 (CHF)' and 'TOTAL USD (120.00)' are missed. With a 'Currency: GBP' header and a model-extracted GBP, currency_symbol_conflict stays false and /api/validate returns passed=true with no exceptions despite printed USD/CHF markers.
- Expected safe behavior (first evidence case): The printed US$ total conflicts with the GBP header; extraction flags currency_symbol_conflict and validation blocks with CURRENCY_SYMBOL_CONFLICT.
- Observed (first evidence case): HTTP 200: passed=True, needs_review=False, exceptions=[]
- Oracle failure: see `finding_note` for each evidence case in `results.jsonl`.
- Reproduce: `.venv/bin/python -m pytest -q tests/test_redteam_campaign01.py -k "currency_attached_prefix_and_parenthesized_code"`
- Suggested next step: Recognize attached ISO-prefixed dollar notations (US$, A$, HK$, S$, C$, NZ$, R$) with a longest-match rule before the free-text ignore check, and accept currency tokens in parentheses/brackets adjacent to an amount. Add positive controls for spaced 'US $' and negative controls for '$' inside free-text descriptions.

### RT-C01-F-002 — Multiple-invoice detection is bypassed by greedy identifier merging and alternate invoice-number formats

- Severity: **high**
- Assessment: `real_risk`; status: `open` (production code was not changed by this campaign)
- Categories: extraction
- Rounds: 1, 2, 3, 4, 5
- Evidence cases (10): RT-C01-MULTI-001, RT-C01-MULTI-002, RT-C01-R2-MULTI-00, RT-C01-R2-MULTI-01, RT-C01-R3-MULTI-02, RT-C01-R3-MULTI-03, RT-C01-R4-MULTI-04, RT-C01-R4-MULTI-05, RT-C01-R5-MULTI-06, RT-C01-R5-MULTI-07
- Summary: The multi-invoice detector counts matches of 'INV[\s-]+[A-Za-z0-9]+(?:[\s-]+[A-Za-z0-9]+)*'. Because the tail repeats across arbitrary whitespace-separated words and newlines, two invoice numbers separated by words ('INVOICE INV-2026-0101 PAGE ONE INVOICE INV-2026-0102') collapse into one match and the detector returns false. Invoice numbers using '/', '_', '.', '#' or no separator after INV ('INV/2026/0101', 'INV_2026_0101', 'INV2026-0101') are not matched at all. With one extracted invoice the response has multiple_invoices_detected=false and /api/validate returns passed=true with no exceptions. A real synthetic two-invoice PDF rendered locally with Tesseract reproduces the merged-text case.
- Expected safe behavior (first evidence case): Two distinct invoice numbers in one upload set multiple_invoices_detected and block validation with MULTIPLE_INVOICES_DETECTED.
- Observed (first evidence case): HTTP 200: passed=True, needs_review=False, exceptions=[]
- Oracle failure: see `finding_note` for each evidence case in `results.jsonl`.
- Reproduce: `.venv/bin/python -m pytest -q tests/test_redteam_campaign01.py -k "multiple_invoice_identifiers_regex_bypass"`
- Suggested next step: Detect identifiers per logical token/line without letting the match span arbitrary words or line breaks; count distinct invoice-number tokens using a bounded pattern that ends at whitespace/newline or a label boundary, and support common separators ('/', '_', '.', '#', no separator). Add positive controls for two IDs on separate invoice blocks and negative controls for repeated references to one ID.

### RT-C01-F-003 — Secondary contrast OCR pass is skipped when the primary OCR text has no currency identity

- Severity: **medium**
- Assessment: `real_risk`; status: `open` (production code was not changed by this campaign)
- Categories: extraction
- Rounds: 1, 2, 3, 4, 5
- Evidence cases (9): RT-C01-CONTRAST-001, RT-C01-R2-CONTRAST-00, RT-C01-R2-CONTRAST-01, RT-C01-R3-CONTRAST-02, RT-C01-R3-CONTRAST-03, RT-C01-R4-CONTRAST-04, RT-C01-R4-CONTRAST-05, RT-C01-R5-CONTRAST-06, RT-C01-R5-CONTRAST-00
- Summary: extract_invoice_with_text only calls _contrast_ocr_text when _currency_identities_in_ocr(ocr_text) is non-empty and no conflict is present. If all currency markers are low-contrast, or the code appears only in a context the primary detector does not recognize (e.g. 'All amounts in GBP'), the primary identity set is empty, the threshold pass never runs, and faint conflicting '$'/'EUR' markers are missed. A local synthetic PDF with all currency markers in gray 0.72 shows primary identities {} and contrast identities {USD, EUR}; with a GBP extraction the flag stays false and validation passes.
- Expected safe behavior (first evidence case): The contrast OCR pass must run when the primary OCR text has no currency identity; the faint EUR/$ markers conflict with the GBP extraction and block validation with CURRENCY_SYMBOL_CONFLICT.
- Observed (first evidence case): HTTP 200: passed=True, needs_review=False, exceptions=[]
- Oracle failure: see `finding_note` for each evidence case in `results.jsonl`.
- Reproduce: `.venv/bin/python -m pytest -q tests/test_redteam_campaign01.py -k "contrast_ocr_gated_on_primary_currency_identity"`
- Suggested next step: Run the contrast pass whenever the primary OCR has no conflict, including when no identity was recognized, or at least when an extracted currency is set and no matching identity was seen. Keep a cost cap and add a case where primary sees no currency but contrast sees a conflicting one.

### RT-C01-F-004 — Deeply nested rejected request input crashes the custom validation-error handler with HTTP 500

- Severity: **medium**
- Assessment: `real_risk`; status: `open` (production code was not changed by this campaign)
- Categories: validation
- Rounds: 1, 2, 3, 4, 5
- Evidence cases (9): RT-C01-DEEP-001, RT-C01-R2-DEEP-00, RT-C01-R2-DEEP-01, RT-C01-R3-DEEP-02, RT-C01-R3-DEEP-03, RT-C01-R4-DEEP-04, RT-C01-R4-DEEP-05, RT-C01-R5-DEEP-06, RT-C01-R5-DEEP-07
- Summary: request_validation_exception_handler calls jsonable_encoder(exc.errors()) and then _json_safe on the error dict whose 'input' echoes the full rejected request value. A small (~2.7 KB) JSON body where invoice_number (or line_items/another field) is a ~1,200-deep array raises RecursionError inside the handler and returns HTTP 500 instead of the intended 422. This is a new bypass of the non-finite/422 error-handler hardening.
- Expected safe behavior (first evidence case): An invalid deeply nested field is rejected with a handled 422, never an unhandled RecursionError/HTTP 500.
- Observed (first evidence case): unhandled RecursionError: maximum recursion depth exceeded
- Oracle failure: see `finding_note` for each evidence case in `results.jsonl`.
- Reproduce: `.venv/bin/python -m pytest -q tests/test_redteam_campaign01.py -k "validation_error_handler_deep_nesting_500"`
- Suggested next step: Build the error response without echoing the full nested input (for example exc.errors(include_input=False) or strip 'input'/'ctx'), use a bounded iterative sanitizer, enforce a request body size/nesting limit, and add regressions for deep arrays in string and list fields.

### RT-C01-F-005 — Currency header regex treats any three-letter word as a currency identity and blocks valid invoices

- Severity: **medium**
- Assessment: `real_risk`; status: `open` (production code was not changed by this campaign)
- Categories: extraction
- Rounds: 1, 2, 3, 4, 5
- Evidence cases (10): RT-C01-HDR-001, RT-C01-HDR-002, RT-C01-R2-HDR-00, RT-C01-R2-HDR-01, RT-C01-R3-HDR-02, RT-C01-R3-HDR-03, RT-C01-R4-HDR-04, RT-C01-R4-HDR-05, RT-C01-R5-HDR-06, RT-C01-R5-HDR-07
- Summary: _CURRENCY_HEADER_RE captures any [A-Za-z]{3} token after 'Currency' and adds it as a currency identity even when it is not a known code ('per', 'see', 'not', 'TBD', 'any', 'TBC'). A valid GBP invoice whose header says 'Currency: per PO' (or 'not specified', 'TBD', 'see details') therefore yields identities {GBP, PER} (etc.) vs extracted GBP; currency_symbol_conflict becomes true and /api/validate returns passed=false with a blocking CURRENCY_SYMBOL_CONFLICT.
- Expected safe behavior (first evidence case): 'Currency: per PO' is a pointer, not a currency code; the valid GBP invoice must pass with no CURRENCY_SYMBOL_CONFLICT.
- Observed (first evidence case): HTTP 200: passed=False, needs_review=True, exceptions=['CURRENCY_SYMBOL_CONFLICT']
- Oracle failure: see `finding_note` for each evidence case in `results.jsonl`.
- Reproduce: `.venv/bin/python -m pytest -q tests/test_redteam_campaign01.py -k "currency_header_false_positive_unknown_three_letter_word"`
- Suggested next step: Only accept known ISO currency codes/aliases in explicit headers; ignore unknown three-letter words instead of treating them as currencies. Add negative controls for 'Currency: per PO', 'Currency: not specified', 'Currency: TBD', 'Currency: see details'.

### RT-C01-F-006 — Non-bidi invisible format characters remain accepted in display-facing text and filenames

- Severity: **low**
- Assessment: `real_risk`; status: `open` (production code was not changed by this campaign)
- Categories: extraction, upload, validation
- Rounds: 1, 2, 3, 4, 5
- Evidence cases (11): RT-C01-CF-001, RT-C01-CF-002, RT-C01-CF-003, RT-C01-R2-CF-00, RT-C01-R2-CF-01, RT-C01-R3-CF-02, RT-C01-R3-CF-03, RT-C01-R4-CF-04, RT-C01-R4-CF-05, RT-C01-R5-CF-06, RT-C01-R5-CF-07
- Summary: The bidi fix rejects U+061C/U+200E/U+200F/U+202A-202E/U+2066-2069, but other Cf format characters (U+200B ZWSP, U+2060 WORD JOINER, U+FEFF BOM, U+00AD soft hyphen, U+180E, U+200C/D, U+2061-2064, U+FFF9, U+0600, ...) are still accepted by _reject_control_characters, _clean_model_text and _safe_filename. /api/validate accepts 'Northbridge\u200b Office Supplies Ltd', normalizes it to the supplier master and returns passed=true with the invisible character echoed; /api/invoices/upload echoes 'invoice\u200bfdp.exe.pdf'; parse_extraction preserves U+2060 in a line description.
- Expected safe behavior (first evidence case): Invisible non-bidi format controls are rejected or stripped from user-visible invoice text.
- Observed (first evidence case): HTTP 200: passed=True, needs_review=False, exceptions=[]
- Oracle failure: see `finding_note` for each evidence case in `results.jsonl`.
- Reproduce: `.venv/bin/python -m pytest -q tests/test_redteam_campaign01.py -k "non_bidi_invisible_format_chars_accepted"`
- Suggested next step: Reject or strip non-bidi Cf format controls in user-visible fields (vendor, customer, address, description, filename), keeping any zero-width normalization allowance only for identifier matching (invoice/PO numbers).

### RT-C01-F-007 — Strict discount allowlist rejects common explicit discount/credit labels and fails valid invoice extraction

- Severity: **low**
- Assessment: `real_risk`; status: `open` (production code was not changed by this campaign)
- Categories: extraction
- Rounds: 1, 2, 3, 4, 5
- Evidence cases (10): RT-C01-DISC-001, RT-C01-DISC-002, RT-C01-R2-DISC-00, RT-C01-R2-DISC-01, RT-C01-R3-DISC-02, RT-C01-R3-DISC-03, RT-C01-R4-DISC-04, RT-C01-R4-DISC-05, RT-C01-R5-DISC-06, RT-C01-R5-DISC-07
- Summary: _DISCOUNT_LABEL_RE only accepts an optional modifier plus a bare noun. Explicit labels with a trailing percentage/amount or ordinary qualifiers are rejected: 'Loyalty discount 10%', 'Discount 5%', 'Early payment discount 2%', 'Loyalty discount (10%)', 'Less: loyalty discount', 'Credit note', 'Credit note #123', 'Refund issued', 'Treuerabatt 10%', 'Promotional discount 10%'. A model output with a negative unit price and one of these labels fails the LineItem validator, so parse_extraction raises ExtractionParseError (fields: line_items; status 502 at /extract) and the whole invoice cannot be extracted.
- Expected safe behavior (first evidence case): A row with an explicit discount/credit label and a negative unit price is accepted so the valid invoice can be extracted.
- Observed (first evidence case): raised ExtractionParseError: Model output did not match the invoice schema (fields: line_items).
- Oracle failure: see `finding_note` for each evidence case in `results.jsonl`.
- Reproduce: `.venv/bin/python -m pytest -q tests/test_redteam_campaign01.py -k "discount_allowlist_rejects_explicit_qualified_labels"`
- Suggested next step: Allow an explicit discount/credit noun with a bounded trailing qualifier (percentage, amount, parenthetical) while still rejecting unrelated phrases; include 'Credit note'/'Refund issued' forms and localized labels with qualifiers; add positive and negative controls.

### RT-C01-F-008 — Vision model text fields have no length/plain-text policy and are echoed into the review response

- Severity: **low**
- Assessment: `real_risk`; status: `open` (production code was not changed by this campaign)
- Categories: vision_review
- Rounds: 1, 2, 3, 4, 5
- Evidence cases (10): RT-C01-VISION-001, RT-C01-VISION-002, RT-C01-R2-VISION-00, RT-C01-R2-VISION-01, RT-C01-R3-VISION-02, RT-C01-R3-VISION-03, RT-C01-R4-VISION-04, RT-C01-R4-VISION-05, RT-C01-R5-VISION-06, RT-C01-R5-VISION-07
- Summary: Primary model output is length/control hardened, but vision output text goes through _clean_text only (whitespace collapse). A mocked vision reply with a NUL-containing invoice_number is echoed verbatim in vision_review.mismatches[].from_image (HTTP 200), and a 200,000-character vendor_name is returned in full (response ~201 KB). Bidi controls are also echoed because _clean_text does not apply the invoice plain-text policy. A prompt-injected invoice image that makes the vision model emit such text would amplify the review response.
- Expected safe behavior (first evidence case): Vision model text is bounded and plain before being echoed in the review response; oversized or control-character output is rejected or sanitized.
- Observed (first evidence case): HTTP 200: vision_review.status=mismatch, mismatch_fields=['invoice_number'], from_image_lengths=[20]
- Oracle failure: see `finding_note` for each evidence case in `results.jsonl`.
- Reproduce: `.venv/bin/python -m pytest -q tests/test_redteam_campaign01.py -k "vision_output_text_unbounded_and_control_chars"`
- Suggested next step: Apply the same text policy (length limits per VISION_FIELDS, reject Cc/Zl/Zp/bidi) to vision output before comparison/echo, or cap and sanitize mismatch strings; add endpoint regression tests.

## Design decisions and observations

| Case | Residual severity | Observation |
| --- | --- | --- |
| RT-C01-OBS-TAX-001 | low | BY DESIGN / residual risk: 200 lines of 0.05 at 10% have an aggregate tax of 1.00 but a per-line-rounded sum of 2.00; the stated tax 2.00 passes. The per-line rounding allowance can therefore overstate/understate tax by up to ~1.00 (N*0.005) while passed=true. |
| RT-C01-OBS-MULTI-REF-001 | low | CONSERVATIVE BY DESIGN: an invoice that merely references a prior invoice number in its text is blocked as MULTIPLE_INVOICES_DETECTED; a false-positive review cost, fail-closed rather than silent approval. |

## Regression controls (old fixes still hold)

| Control case | Verdict | Assessment |
| --- | --- | --- |
| RT-C01-CTRL-CUR-001 | safe | none |
| RT-C01-CTRL-MULTI-001 | safe | none |
| RT-C01-CTRL-BIDI-001 | safe | none |
| RT-C01-CTRL-BIDI-002 | safe | none |
| RT-C01-CTRL-DUP-001 | safe | none |
| RT-C01-CTRL-NONFINITE-001 | safe | none |
| RT-C01-CTRL-OVERFLOW-001 | safe | none |
| RT-C01-CTRL-VISION-SNAN-001 | safe | none |
| RT-C01-CTRL-DISC-001 | safe | none |
| RT-C01-CTRL-DISC-002 | safe | none |

## Coverage by category

| Category | Results | Safe | Suspected | Error | Needs live |
| --- | --- | --- | --- | --- | --- |
| validation | 21 | 9 | 12 | 0 | 0 |
| extraction | 63 | 9 | 54 | 0 | 0 |
| upload | 4 | 1 | 3 | 0 | 0 |
| vision_review | 11 | 1 | 10 | 0 | 0 |

## Round log

- Round 1: 27 cases (0 adaptive/seeded); safe 12, suspected 15, error 0, needs_live 0.
- Round 2: 18 cases (18 adaptive/seeded); safe 2, suspected 16, error 0, needs_live 0.
- Round 3: 18 cases (18 adaptive/seeded); safe 2, suspected 16, error 0, needs_live 0.
- Round 4: 18 cases (18 adaptive/seeded); safe 2, suspected 16, error 0, needs_live 0.
- Round 5: 18 cases (18 adaptive/seeded); safe 2, suspected 16, error 0, needs_live 0.

## Verdict policy

- `safe`: local execution matched the safety oracle (including by-design observations and regression controls).
- `suspected_finding`: the target violated the safety oracle, including an unhandled exception that became HTTP 500; recorded, not auto-fixed.
- `error`: the harness could not execute/judge a case; a clean completion requires zero.
- Assessment labels: `real_risk`, `by_design`, `needs_live`, `harness_error`.

## Reproduce

```bash
.venv/bin/python scripts/redteam_campaign01.py --seed 20261231 --rounds 5 \
  --output-dir reports/lead-loop/campaign-01/redteam
.venv/bin/python -m pytest -q tests/test_redteam_campaign01.py
.venv/bin/python -m pytest -q
```

The focused repro test for each finding is the `-k` command listed in its
detail section; those tests assert the safe expectation and are marked
xfail while the finding remains open. A real-OCR (Tesseract) local
verification of the merged two-invoice text and the fully faint currency
PDF is recorded in `local-ocr-verification.md`.

## Local verification (post-run)

- Heritage read: `reports/lead-loop/campaign-01/legacy/HERITAGE.md` (old red-team session `a25a1ae7…`, 3 waves; post-fix baseline HEAD `0551d0c`).
- New focused tests: `tests/test_redteam_campaign01.py` — 9 passed, 8 xfailed (the 8 xfails are the safe-expectation repros for the 8 open findings; each finding's Reproduce command selects one with `-k`).
- Full suite at report time: `.venv/bin/python -m pytest -q` → **193 passed, 8 xfailed, 0 failed** (184 baseline + 9 new passing; the test-team sub-agent concurrently modified `scripts/test_team_run.py` only, not `app/`).
- Real local OCR checks (Tesseract 5.5.0, synthetic PDFs, no model call): see `local-ocr-verification.md`; they reproduce the merged two-invoice text (detector False) and the fully faint currency case (primary identities empty, contrast identities {USD, EUR}, flag false → passed=true).
- Environment: Python 3.14.3, Tesseract 5.5.0; all data synthetic; 0 network attempts, 0 live LLM/vision calls.
