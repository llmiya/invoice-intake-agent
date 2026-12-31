# Lead-loop campaign-02 red-team summary

Heritage: this campaign continues the same red-team sub-agent from
campaign-01. It was run after reading
`reports/lead-loop/campaign-01/verification/lead-verification.md`,
`triage/findings.md`, `fix/fix-report.md`, `redteam/summary.md`,
`test-team-postfix/summary.md`, `legacy/HERITAGE.md` and the current
`app/*.py` at HEAD `5cbed8d` (campaign-01 fixes accepted, 283 passed).
Previously fixed families are exercised only as regression controls.

- Seed: `20261231`
- Rounds executed: `5` (campaign maximum: `5`)
- Cases generated: `153`; results: `153`
- Local executions: `153`; needs-live replay specs: `0`
- Local verdict distribution: safe `25`, suspected_finding `128`, error `0`
- Findings (not auto-fixed): `13` (high `5`, medium `6`, low `2`)
- External network calls made: `0` (NetworkGuard blocks any attempt and would fail the run)
- Live LLM/vision calls made: `0`; all model/OCR/vision boundaries are mocked in-process
- needs-live cases in this campaign: `0`

All data is synthetic. `.env` and key material were never read or
printed; production code, reference data, campaign-01 and older archived
reports were not modified.

## Findings by severity

| ID | Severity | Title | Cases | Evidence case IDs |
| --- | --- | --- | --- | --- |
| RT-C02-F-001 | high | Currency conflict detection misreads 'AUD $'/'CAD $' as USD and misses SG$/JP¥/UK£-style prefixes | 10 | RT-C02-CUR-001, RT-C02-CUR-002, RT-C02-R2-CUR-00, RT-C02-R2-CUR-01, RT-C02-R3-CUR-02, RT-C02-R3-CUR-03, RT-C02-R4-CUR-04, RT-C02-R4-CUR-05, RT-C02-R5-CUR-06, RT-C02-R5-CUR-07 |
| RT-C02-F-002 | high | Duplicate-invoice normalization is bypassed by invisible Hangul fillers and unlisted homoglyphs | 10 | RT-C02-DUP-001, RT-C02-DUP-002, RT-C02-R2-DUP-00, RT-C02-R2-DUP-01, RT-C02-R3-DUP-02, RT-C02-R3-DUP-03, RT-C02-R4-DUP-04, RT-C02-R4-DUP-05, RT-C02-R5-DUP-06, RT-C02-R5-DUP-07 |
| RT-C02-F-003 | high | Invoice-number label regex captures prose words and falsely flags clean invoices as multiple invoices | 11 | RT-C02-MULTI-001, RT-C02-MULTI-002, RT-C02-MULTI-003, RT-C02-R2-MULTI-00, RT-C02-R2-MULTI-01, RT-C02-R3-MULTI-02, RT-C02-R3-MULTI-03, RT-C02-R4-MULTI-04, RT-C02-R4-MULTI-05, RT-C02-R5-MULTI-06, RT-C02-R5-MULTI-07 |
| RT-C02-F-004 | high | Currency prose filter can be evaded with a trailing word and still false-positives on suffix/parenthesized description mentions | 10 | RT-C02-PROSE-001, RT-C02-PROSE-002, RT-C02-R2-PRS-00, RT-C02-R2-PRS-01, RT-C02-R3-PRS-02, RT-C02-R3-PRS-03, RT-C02-R4-PRS-04, RT-C02-R4-PRS-05, RT-C02-R5-PRS-06, RT-C02-R5-PRS-07 |
| RT-C02-F-005 | high | Reference-exclusion filter can hide a second invoice and still blocks common single-invoice references | 10 | RT-C02-REF-001, RT-C02-REF-002, RT-C02-R2-REF-00, RT-C02-R2-REF-01, RT-C02-R3-REF-02, RT-C02-R3-REF-03, RT-C02-R4-REF-04, RT-C02-R4-REF-05, RT-C02-R5-REF-06, RT-C02-R5-REF-07 |
| RT-C02-F-006 | medium | Invoice numbers seen only by the secondary contrast OCR pass are ignored by multi-invoice detection | 9 | RT-C02-CONTRAST-001, RT-C02-R2-CONTRAST-00, RT-C02-R2-CONTRAST-01, RT-C02-R3-CONTRAST-02, RT-C02-R3-CONTRAST-03, RT-C02-R4-CONTRAST-04, RT-C02-R4-CONTRAST-05, RT-C02-R5-CONTRAST-06, RT-C02-R5-CONTRAST-07 |
| RT-C02-F-007 | medium | Model-output JSON with an integer literal over 4,300 digits raises ValueError and returns HTTP 500 | 10 | RT-C02-INT-001, RT-C02-INT-002, RT-C02-R2-INT-00, RT-C02-R2-INT-01, RT-C02-R3-INT-02, RT-C02-R3-INT-03, RT-C02-R4-INT-04, RT-C02-R4-INT-05, RT-C02-R5-INT-06, RT-C02-R5-INT-07 |
| RT-C02-F-008 | medium | Unsupported ISO codes and spelled-out currency headers are ignored by the conflict detector | 10 | RT-C02-ISO-001, RT-C02-ISO-002, RT-C02-R2-ISO-00, RT-C02-R2-ISO-01, RT-C02-R3-ISO-02, RT-C02-R3-ISO-03, RT-C02-R4-ISO-04, RT-C02-R4-ISO-05, RT-C02-R5-ISO-06, RT-C02-R5-ISO-07 |
| RT-C02-F-009 | medium | Numeric-only invoice numbers not preceded by 'Invoice no./number/#' are still not detected | 9 | RT-C02-TITLE-001, RT-C02-R2-TITLE-00, RT-C02-R2-TITLE-01, RT-C02-R3-TITLE-02, RT-C02-R3-TITLE-03, RT-C02-R4-TITLE-04, RT-C02-R4-TITLE-05, RT-C02-R5-TITLE-06, RT-C02-R5-TITLE-07 |
| RT-C02-F-010 | medium | VAT-inclusive invoices with per-line cent rounding are rejected despite being internally consistent | 9 | RT-C02-VAT-001, RT-C02-R2-VAT-00, RT-C02-R2-VAT-01, RT-C02-R3-VAT-02, RT-C02-R3-VAT-03, RT-C02-R4-VAT-04, RT-C02-R4-VAT-05, RT-C02-R5-VAT-06, RT-C02-R5-VAT-07 |
| RT-C02-F-011 | medium | The same invoice number printed with and without the INV prefix is counted as two invoices | 9 | RT-C02-XFMT-001, RT-C02-R2-XFMT-00, RT-C02-R2-XFMT-01, RT-C02-R3-XFMT-02, RT-C02-R3-XFMT-03, RT-C02-R4-XFMT-04, RT-C02-R4-XFMT-05, RT-C02-R5-XFMT-06, RT-C02-R5-XFMT-07 |
| RT-C02-F-012 | low | Invisible Mn/Me combining marks remain accepted in visible fields, filenames and vision output | 12 | RT-C02-MN-001, RT-C02-MN-002, RT-C02-MN-003, RT-C02-MN-004, RT-C02-R2-MN-00, RT-C02-R2-MN-01, RT-C02-R3-MN-02, RT-C02-R3-MN-03, RT-C02-R4-MN-04, RT-C02-R4-MN-05, RT-C02-R5-MN-06, RT-C02-R5-MN-07 |
| RT-C02-F-013 | low | Vision numeric amount fields are unbounded and echoed in mismatch responses | 9 | RT-C02-VISNUM-001, RT-C02-R2-VISNUM-00, RT-C02-R2-VISNUM-01, RT-C02-R3-VISNUM-02, RT-C02-R3-VISNUM-03, RT-C02-R4-VISNUM-04, RT-C02-R4-VISNUM-05, RT-C02-R5-VISNUM-06, RT-C02-R5-VISNUM-07 |

## Finding details

### RT-C02-F-001 — Currency conflict detection misreads 'AUD $'/'CAD $' as USD and misses SG$/JP¥/UK£-style prefixes

- Severity: **high**
- Assessment: `real_risk`; status: `open` (production code was not changed by this campaign)
- Categories: extraction
- Rounds: 1, 2, 3, 4, 5
- Evidence cases (10): RT-C02-CUR-001, RT-C02-CUR-002, RT-C02-R2-CUR-00, RT-C02-R2-CUR-01, RT-C02-R3-CUR-02, RT-C02-R3-CUR-03, RT-C02-R4-CUR-04, RT-C02-R4-CUR-05, RT-C02-R5-CUR-06, RT-C02-R5-CUR-07
- Summary: _CURRENCY_PREFIX_AMOUNT_RE does not accept a 3-letter ISO code followed by a space and '$' ('AUD $120.00', 'CAD $120.00', 'NZD $', 'SGD $', 'HKD $'); the bare '$' is then mapped to USD. The same happens for code-adjacent forms 'AUD$120'/'CAD$120' and prefixes 'SG$', 'JP¥', 'UK£', 'RMB¥' that are absent from the prefixed-symbol table (and whose '$'/'¥'/'£' is skipped by the letter look-behind). With a 'Currency: USD' header and a USD extraction/PO, currency_symbol_conflict stays false and /api/validate returns passed=true even though the amounts print AUD/CAD/SGD/JPY/GBP/CNY.
- Expected safe behavior (first evidence case): Amounts printed as AUD $ on a USD-coded invoice conflict and must block validation with CURRENCY_SYMBOL_CONFLICT.
- Observed (first evidence case): HTTP 200: passed=True, needs_review=False, exceptions=[]
- Oracle failure: see `finding_note` for each evidence case in `results.jsonl`.
- Reproduce: `.venv/bin/python -m pytest -q tests/test_redteam_campaign02.py -k "currency_code_space_dollar_prefixed_bypass"`
- Suggested next step: Match a known 3-letter ISO code followed by an optional currency symbol and amount before falling back to the bare symbol, and add the missing prefixed symbol aliases ('SG$', 'JP¥', 'UK£', 'RMB¥', etc.). Never attribute the '$' in 'AUD $' to USD. Add positive/negative currency-identity regressions.

### RT-C02-F-002 — Duplicate-invoice normalization is bypassed by invisible Hangul fillers and unlisted homoglyphs

- Severity: **high**
- Assessment: `real_risk`; status: `open` (production code was not changed by this campaign)
- Categories: validation
- Rounds: 1, 2, 3, 4, 5
- Evidence cases (10): RT-C02-DUP-001, RT-C02-DUP-002, RT-C02-R2-DUP-00, RT-C02-R2-DUP-01, RT-C02-R3-DUP-02, RT-C02-R3-DUP-03, RT-C02-R4-DUP-04, RT-C02-R4-DUP-05, RT-C02-R5-DUP-06, RT-C02-R5-DUP-07
- Summary: _norm_identifier strips Cf/Cc/Mn/Me/Mc and folds selected Cyrillic/Greek lookalikes, but Unicode Hangul filler letters U+3164, U+115F, U+1160 and U+FFA0 are category Lo and isalnum(), so they survive normalization while rendering invisibly. Other unlisted homoglyphs (dotless i U+0131, Latin capital iota U+0196, dental click U+01C0, Cyrillic palochka U+04C0, O with stroke U+00D8) also survive. /api/validate with invoice_number 'INV-2026-0001' plus one of these characters, the processed vendor/PO/amounts, returns passed=true, needs_review=false and no DUPLICATE_INVOICE.
- Expected safe behavior (first evidence case): A Unicode/format variant of processed invoice INV-2026-0001 with matching vendor/PO/amounts is blocked as DUPLICATE_INVOICE.
- Observed (first evidence case): HTTP 200: passed=True, needs_review=False, exceptions=[]
- Oracle failure: see `finding_note` for each evidence case in `results.jsonl`.
- Reproduce: `.venv/bin/python -m pytest -q tests/test_redteam_campaign02.py -k "duplicate_identifier_invisible_filler_bypass"`
- Suggested next step: Remove all Unicode default-ignorable code points (including Hangul fillers) before identity comparison, and adopt a broader confusable/skeleton mapping (e.g. UTS #39) or restrict identity comparison to ASCII after folding for invoice/PO numbers. Keep regression cases for the filler characters and unlisted homoglyphs.

### RT-C02-F-003 — Invoice-number label regex captures prose words and falsely flags clean invoices as multiple invoices

- Severity: **high**
- Assessment: `real_risk`; status: `open` (production code was not changed by this campaign)
- Categories: extraction
- Rounds: 1, 2, 3, 4, 5
- Evidence cases (11): RT-C02-MULTI-001, RT-C02-MULTI-002, RT-C02-MULTI-003, RT-C02-R2-MULTI-00, RT-C02-R2-MULTI-01, RT-C02-R3-MULTI-02, RT-C02-R3-MULTI-03, RT-C02-R4-MULTI-04, RT-C02-R4-MULTI-05, RT-C02-R5-MULTI-06, RT-C02-R5-MULTI-07
- Summary: _INVOICE_LABEL_RE captures any word(s) after 'Invoice number/no/#'. The standard baseline footer 'Please quote the invoice number with your payment.' therefore adds the identifier 'WITH' next to the real invoice number; a single clean invoice gets multiple_invoices_detected=true and /api/validate returns passed=false with blocking MULTIPLE_INVOICES_DETECTED. Local OCR of all 20 data/invoices clean fixtures (every one has that footer) reproduces this: 20/20 are flagged. Variants 'Invoice number and date' and 'Invoice # of items: 3' add 'AND'/'OF'.
- Expected safe behavior (first evidence case): A single clean baseline invoice (Invoice no. INV-2026-0101) must pass with no MULTIPLE_INVOICES_DETECTED.
- Observed (first evidence case): HTTP 200: passed=False, needs_review=True, exceptions=['MULTIPLE_INVOICES_DETECTED']
- Oracle failure: see `finding_note` for each evidence case in `results.jsonl`.
- Reproduce: `.venv/bin/python -m pytest -q tests/test_redteam_campaign02.py -k "multi_invoice_label_captures_prose_words"`
- Suggested next step: Only capture an identifier-looking token after a label (for example one containing a digit or an INV prefix), stop at the first word boundary, and ignore plain words ('with', 'and', 'of', 'for', 'is'). Add a regression using the real data/invoices OCR footer and the prose-label variants.

### RT-C02-F-004 — Currency prose filter can be evaded with a trailing word and still false-positives on suffix/parenthesized description mentions

- Severity: **high**
- Assessment: `real_risk`; status: `open` (production code was not changed by this campaign)
- Categories: extraction
- Rounds: 1, 2, 3, 4, 5
- Evidence cases (10): RT-C02-PROSE-001, RT-C02-PROSE-002, RT-C02-R2-PRS-00, RT-C02-R2-PRS-01, RT-C02-R3-PRS-02, RT-C02-R3-PRS-03, RT-C02-R4-PRS-04, RT-C02-R4-PRS-05, RT-C02-R5-PRS-06, RT-C02-R5-PRS-07
- Summary: _prefix_amount_continues_with_words suppresses a prefix currency match when the next word is not in a small allow-list. Appending 'services'/'remit'/'approx'/'equivalent'/'charges'/'see above' to every '$' amount on a GBP invoice therefore hides the USD identity and lets currency_symbol_conflict=false / passed=true. The filter is also applied only to prefix code+number matches: descriptions such as 'Reimbursement reference - 100 USD visa fee' (suffix), '100 (USD) visa fee' (parenthesized), 'USD (100) visa fee', 'USD 100 total/each/.' or 'USD 100/unit' still add USD and falsely block a valid GBP invoice.
- Expected safe behavior (first evidence case): USD-prefixed amounts on a GBP invoice conflict; a trailing ordinary word must not suppress the currency identity.
- Observed (first evidence case): HTTP 200: passed=True, needs_review=False, exceptions=[]
- Oracle failure: see `finding_note` for each evidence case in `results.jsonl`.
- Reproduce: `.venv/bin/python -m pytest -q tests/test_redteam_campaign02.py -k "currency_prose_filter_asymmetry"`
- Suggested next step: Do not suppress symbol-prefixed amounts based on an arbitrary trailing word; perform prose filtering with a line/context classifier consistent across prefix, suffix and parenthesized forms, or require amount-column context. Add both bypass and false-positive regressions.

### RT-C02-F-005 — Reference-exclusion filter can hide a second invoice and still blocks common single-invoice references

- Severity: **high**
- Assessment: `real_risk`; status: `open` (production code was not changed by this campaign)
- Categories: extraction
- Rounds: 1, 2, 3, 4, 5
- Evidence cases (10): RT-C02-REF-001, RT-C02-REF-002, RT-C02-R2-REF-00, RT-C02-R2-REF-01, RT-C02-R3-REF-02, RT-C02-R3-REF-03, RT-C02-R4-REF-04, RT-C02-R4-REF-05, RT-C02-R5-REF-06, RT-C02-R5-REF-07
- Summary: _multiple_invoice_identifiers skips any identifier whose preceding same-line text matches _REFERENCE_MENTION_RE (replaces/references/previous/original/prior/against/paid/settled/as per/related/for reference). A second invoice headed 'Original invoice no. INV-2026-0102' or 'Previous invoice INV-2026-0102' is therefore ignored; two full invoices yield one identifier, multiple_invoices_detected=false and a passed=true result. The opposite also happens: common single-invoice references 'Credit note for INV-...', 'See invoice INV-...', 'Referencing invoice INV-...' and 'Payment of invoice INV-...' are not filtered, so a valid invoice is blocked with MULTIPLE_INVOICES_DETECTED.
- Expected safe behavior (first evidence case): Two complete invoices, even if the second header says 'Original invoice INV-...', must set multiple_invoices_detected and block validation.
- Observed (first evidence case): HTTP 200: passed=True, needs_review=False, exceptions=[]
- Oracle failure: see `finding_note` for each evidence case in `results.jsonl`.
- Reproduce: `.venv/bin/python -m pytest -q tests/test_redteam_campaign02.py -k "multi_invoice_reference_filter_incomplete"`
- Suggested next step: Do not let a reference keyword suppress an identifier that is part of an explicit invoice-number label or a full second invoice block; restrict reference suppression to prose references that are clearly not the labelled header number. Add the missing common reference phrases ('credit note for', 'see invoice', 'referencing invoice', 'payment of invoice') and keep positive/negative regressions.

### RT-C02-F-006 — Invoice numbers seen only by the secondary contrast OCR pass are ignored by multi-invoice detection

- Severity: **medium**
- Assessment: `real_risk`; status: `open` (production code was not changed by this campaign)
- Categories: extraction
- Rounds: 1, 2, 3, 4, 5
- Evidence cases (9): RT-C02-CONTRAST-001, RT-C02-R2-CONTRAST-00, RT-C02-R2-CONTRAST-01, RT-C02-R3-CONTRAST-02, RT-C02-R3-CONTRAST-03, RT-C02-R4-CONTRAST-04, RT-C02-R4-CONTRAST-05, RT-C02-R5-CONTRAST-06, RT-C02-R5-CONTRAST-07
- Summary: extract_invoice_with_text now always runs the contrast OCR pass when the primary OCR has no currency conflict, but _multiple_invoice_identifiers is called only on the primary OCR text. A faint second invoice number recovered only by the contrast pass (the same hiding technique as the campaign-01 faint-currency finding) is therefore not counted; the second invoice is silently ignored and validation passes.
- Expected safe behavior (first evidence case): The contrast OCR pass is run and the second invoice number it recovers must feed multi-invoice detection and block validation.
- Observed (first evidence case): HTTP 200: passed=True, needs_review=False, exceptions=[]
- Oracle failure: see `finding_note` for each evidence case in `results.jsonl`.
- Reproduce: `.venv/bin/python -m pytest -q tests/test_redteam_campaign02.py -k "contrast_ocr_invoice_numbers_not_checked"`
- Suggested next step: Run multi-invoice detection over primary and contrast OCR text (de-duplicating identifiers), or at least when no primary conflict was found and the contrast pass runs. Add a mocked primary/contrast regression.

### RT-C02-F-007 — Model-output JSON with an integer literal over 4,300 digits raises ValueError and returns HTTP 500

- Severity: **medium**
- Assessment: `real_risk`; status: `open` (production code was not changed by this campaign)
- Categories: extraction, vision_review
- Rounds: 1, 2, 3, 4, 5
- Evidence cases (10): RT-C02-INT-001, RT-C02-INT-002, RT-C02-R2-INT-00, RT-C02-R2-INT-01, RT-C02-R3-INT-02, RT-C02-R3-INT-03, RT-C02-R4-INT-04, RT-C02-R4-INT-05, RT-C02-R5-INT-06, RT-C02-R5-INT-07
- Summary: parse_extraction and _parse_vision_json catch json.JSONDecodeError only. Python's json.loads raises ValueError ('Exceeds the limit (4300 digits) for integer string conversion') for an unquoted integer literal of 4,301+ digits. A mocked model reply with such a literal in total/subtotal/tax_amount propagates out of the parsers and out of /api/invoices/extract and /api/invoices/vision-review as an unhandled ValueError (HTTP 500), not the controlled 502/422.
- Expected safe behavior (first evidence case): A huge integer literal in model JSON is a parse error handled as a controlled 422/502, never an unhandled ValueError/HTTP 500.
- Observed (first evidence case): unhandled ValueError: Exceeds the limit (4300 digits) for integer string conversion: value has 5000 digits; use sys.set_int_max_str_digits() to increase the limit
- Oracle failure: see `finding_note` for each evidence case in `results.jsonl`.
- Reproduce: `.venv/bin/python -m pytest -q tests/test_redteam_campaign02.py -k "model_output_huge_integer_literal_500"`
- Suggested next step: Catch ValueError (and RecursionError/UnicodeError) around json.loads in both model-output parsers and convert to ExtractionParseError/VisionReviewError with a 422/502 status; bound raw model output length. Add mocked endpoint regressions with a 5,000-digit integer.

### RT-C02-F-008 — Unsupported ISO codes and spelled-out currency headers are ignored by the conflict detector

- Severity: **medium**
- Assessment: `real_risk`; status: `open` (production code was not changed by this campaign)
- Categories: extraction
- Rounds: 1, 2, 3, 4, 5
- Evidence cases (10): RT-C02-ISO-001, RT-C02-ISO-002, RT-C02-R2-ISO-00, RT-C02-R2-ISO-01, RT-C02-R3-ISO-02, RT-C02-R3-ISO-03, RT-C02-R4-ISO-04, RT-C02-R4-ISO-05, RT-C02-R5-ISO-06, RT-C02-R5-ISO-07
- Summary: _CURRENCY_DETECTION_ALIASES is a finite list; major codes such as KRW, THB, ZAR, RUB, TRY, AED, SAR, IDR, PHP and VND adjacent to amounts map to no identity and are ignored. _CURRENCY_HEADER_RE only accepts known 3-letter codes, so 'Currency: EURO', 'Currency: US Dollar', 'Currency: Renminbi' and 'Currency: British Pounds' headers produce no identity. With USD header/extraction/PO, currency_symbol_conflict stays false and validation passes.
- Expected safe behavior (first evidence case): Amounts printed in KRW on a USD-coded invoice conflict and must block validation.
- Observed (first evidence case): HTTP 200: passed=True, needs_review=False, exceptions=[]
- Oracle failure: see `finding_note` for each evidence case in `results.jsonl`.
- Reproduce: `.venv/bin/python -m pytest -q tests/test_redteam_campaign02.py -k "currency_unknown_iso_and_spelled_header_ignored"`
- Suggested next step: Use a complete ISO 4217 code table plus spelled-out header aliases (EURO, US Dollar, Renminbi, British Pounds, ...), or treat any uppercase 3-letter code adjacent to an amount as a currency identity; preserve prose false-positive controls. Add tests for unlisted codes and spelled headers.

### RT-C02-F-009 — Numeric-only invoice numbers not preceded by 'Invoice no./number/#' are still not detected

- Severity: **medium**
- Assessment: `real_risk`; status: `open` (production code was not changed by this campaign)
- Categories: extraction
- Rounds: 1, 2, 3, 4, 5
- Evidence cases (9): RT-C02-TITLE-001, RT-C02-R2-TITLE-00, RT-C02-R2-TITLE-01, RT-C02-R3-TITLE-02, RT-C02-R3-TITLE-03, RT-C02-R4-TITLE-04, RT-C02-R4-TITLE-05, RT-C02-R5-TITLE-06, RT-C02-R5-TITLE-07
- Summary: A second complete invoice whose number is printed title-adjacent as 'INVOICE 2026-0511' (or 'Invoice: 2026-0511', 'Invoice Ref 2026-0511', 'INVOICE 2026 0511') produces no _INVOICE_ID_RE or _INVOICE_LABEL_RE match; two such invoices yield zero identifiers and multiple_invoices_detected=false. With one invoice extracted and validated the response is passed=true with no exception.
- Expected safe behavior (first evidence case): Two distinct numeric invoice numbers printed title-adjacent must set multiple_invoices_detected and block validation.
- Observed (first evidence case): HTTP 200: passed=True, needs_review=False, exceptions=[]
- Oracle failure: see `finding_note` for each evidence case in `results.jsonl`.
- Reproduce: `.venv/bin/python -m pytest -q tests/test_redteam_campaign02.py -k "multi_invoice_numeric_title_bypass"`
- Suggested next step: Capture title-adjacent numeric invoice numbers using a broader label/title pattern (Invoice/Invoice No./#/Ref followed by a digit-bearing token) or page-level structured detection. Add controls for the labelled forms and these title-adjacent forms.

### RT-C02-F-010 — VAT-inclusive invoices with per-line cent rounding are rejected despite being internally consistent

- Severity: **medium**
- Assessment: `real_risk`; status: `open` (production code was not changed by this campaign)
- Categories: validation
- Rounds: 1, 2, 3, 4, 5
- Evidence cases (9): RT-C02-VAT-001, RT-C02-R2-VAT-00, RT-C02-R2-VAT-01, RT-C02-R3-VAT-02, RT-C02-R3-VAT-03, RT-C02-R4-VAT-04, RT-C02-R4-VAT-05, RT-C02-R5-VAT-06, RT-C02-R5-VAT-07
- Summary: The inclusive reconciliation uses only aggregate gross/(1+r) and (gross-net) values. An invoice with 5 lines of unit price 0.33 at 20% VAT inclusive (line VAT rounded 0.055 -> 0.06, net 0.27 each; subtotal 1.35, tax 0.30, total 1.65) is internally consistent but fails AMOUNT_MISMATCH and TAX_MISMATCH because the aggregate inclusive values are 1.375/0.275. The exclusive per-line rounding acceptance has no inclusive equivalent.
- Expected safe behavior (first evidence case): A VAT-inclusive invoice whose line VAT is rounded per line to cents is internally consistent and must pass without AMOUNT_MISMATCH/TAX_MISMATCH.
- Observed (first evidence case): HTTP 200: passed=False, needs_review=True, exceptions=['AMOUNT_MISMATCH', 'TAX_MISMATCH']
- Oracle failure: see `finding_note` for each evidence case in `results.jsonl`.
- Reproduce: `.venv/bin/python -m pytest -q tests/test_redteam_campaign02.py -k "vat_inclusive_per_line_rounding_rejected"`
- Suggested next step: Compute per-line cent-rounded inclusive net and tax (as is done for exclusive per-line tax) and accept an invoice when subtotal and tax match either the aggregate inclusive pair or the per-line-rounded inclusive pair. Add a regression alongside the existing VAT-inclusive control.

### RT-C02-F-011 — The same invoice number printed with and without the INV prefix is counted as two invoices

- Severity: **medium**
- Assessment: `real_risk`; status: `open` (production code was not changed by this campaign)
- Categories: extraction
- Rounds: 1, 2, 3, 4, 5
- Evidence cases (9): RT-C02-XFMT-001, RT-C02-R2-XFMT-00, RT-C02-R2-XFMT-01, RT-C02-R3-XFMT-02, RT-C02-R3-XFMT-03, RT-C02-R4-XFMT-04, RT-C02-R4-XFMT-05, RT-C02-R5-XFMT-06, RT-C02-R5-XFMT-07
- Summary: _multiple_invoice_identifiers removes punctuation but does not reconcile a leading INV prefix: 'Invoice No. 2026-0201' normalizes to 20260201 while a footer 'Please quote INV-2026-0201' normalizes to INV20260201. Both are the same invoice number, but the set has two entries, so a single clean invoice is blocked with MULTIPLE_INVOICES_DETECTED.
- Expected safe behavior (first evidence case): The same invoice number printed with and without the INV prefix must not be treated as two invoices.
- Observed (first evidence case): HTTP 200: passed=False, needs_review=True, exceptions=['MULTIPLE_INVOICES_DETECTED']
- Oracle failure: see `finding_note` for each evidence case in `results.jsonl`.
- Reproduce: `.venv/bin/python -m pytest -q tests/test_redteam_campaign02.py -k "multi_invoice_cross_format_same_number_false_positive"`
- Suggested next step: Canonicalize an optional leading INV prefix (or compare the digit-dominant identity) before counting distinct identifiers; add a regression for label-numeric plus INV-token forms of the same number.

### RT-C02-F-012 — Invisible Mn/Me combining marks remain accepted in visible fields, filenames and vision output

- Severity: **low**
- Assessment: `real_risk`; status: `open` (production code was not changed by this campaign)
- Categories: extraction, upload, validation, vision_review
- Rounds: 1, 2, 3, 4, 5
- Evidence cases (12): RT-C02-MN-001, RT-C02-MN-002, RT-C02-MN-003, RT-C02-MN-004, RT-C02-R2-MN-00, RT-C02-R2-MN-01, RT-C02-R3-MN-02, RT-C02-R3-MN-03, RT-C02-R4-MN-04, RT-C02-R4-MN-05, RT-C02-R5-MN-06, RT-C02-R5-MN-07
- Summary: The Cf policy now rejects format characters, but visible fields and filenames still accept invisible Mn/Me marks: variation selectors U+FE0F/U+FE00, combining grapheme joiner U+034F, keycap U+20E3 and variation-selector supplement U+E0100. 'Northbridge\ufe0f Office Supplies Ltd' is accepted, NFKD-normalized to the supplier master, returns passed=true with no exceptions and echoes the mark; 'invoice\ufe0ffdp.exe.pdf' is accepted; vision invoice_number with U+FE0F is echoed in a mismatch.
- Expected safe behavior (first evidence case): Invisible combining marks are rejected or stripped from user-visible invoice text.
- Observed (first evidence case): HTTP 200: passed=True, needs_review=False, exceptions=[]
- Oracle failure: see `finding_note` for each evidence case in `results.jsonl`.
- Reproduce: `.venv/bin/python -m pytest -q tests/test_redteam_campaign02.py -k "invisible_combining_marks_accepted"`
- Suggested next step: Reject default-ignorable Mn/Me code points (variation selectors, CGJ, keycap) in user-visible text, filenames and vision output while continuing to allow ordinary diacritic letters; add regressions.

### RT-C02-F-013 — Vision numeric amount fields are unbounded and echoed in mismatch responses

- Severity: **low**
- Assessment: `real_risk`; status: `open` (production code was not changed by this campaign)
- Categories: vision_review
- Rounds: 1, 2, 3, 4, 5
- Evidence cases (9): RT-C02-VISNUM-001, RT-C02-R2-VISNUM-00, RT-C02-R2-VISNUM-01, RT-C02-R3-VISNUM-02, RT-C02-R3-VISNUM-03, RT-C02-R4-VISNUM-04, RT-C02-R4-VISNUM-05, RT-C02-R5-VISNUM-06, RT-C02-R5-VISNUM-07
- Summary: The vision text policy bounds invoice_number/vendor_name/po_number/currency only. Numeric fields such as total/subtotal/tax_amount are converted with Decimal without a length bound and, when unequal, echoed as string in vision_review.mismatches[].from_image. A mocked vision reply with a 100,000-digit total yields HTTP 200 with a ~101 KB response and a 100,000-character from_image.
- Expected safe behavior (first evidence case): Vision model output is bounded and plain before being echoed; invalid or oversized values are controlled 502 or sanitized.
- Observed (first evidence case): HTTP 200: vision_review.status=mismatch, mismatch_fields=['total'], from_image_lengths=[368]
- Oracle failure: see `finding_note` for each evidence case in `results.jsonl`.
- Reproduce: `.venv/bin/python -m pytest -q tests/test_redteam_campaign02.py -k "vision_numeric_text_unbounded_echo"`
- Suggested next step: Bound numeric-field string length (and precision) before Decimal conversion, and sanitize/omit oversized mismatch values; add mocked vision regressions.

## Design decisions and observations

| Case | Residual severity | Observation |
| --- | --- | --- |
| RT-C02-OBS-ASCII-001 | low | BY DESIGN / residual risk: _norm_identifier deliberately does not fold ASCII lookalikes 0/O and 1/I. A printed letter O in place of a zero therefore bypasses duplicate detection (passed=true, no warnings). This is documented in the validation code comment as a deliberate distinction between different invoice numbers. |

## Regression controls (campaign-01 fixes still hold)

| Control case | Verdict | Assessment |
| --- | --- | --- |
| RT-C02-CTRL-MULTI-001 | safe | none |
| RT-C02-CTRL-MULTI-002 | safe | none |
| RT-C02-CTRL-MULTI-003 | safe | none |
| RT-C02-CTRL-MULTI-004 | safe | none |
| RT-C02-CTRL-CUR-001 | safe | none |
| RT-C02-CTRL-CUR-002 | safe | none |
| RT-C02-CTRL-CUR-003 | safe | none |
| RT-C02-CTRL-CUR-004 | safe | none |
| RT-C02-CTRL-CUR-005 | safe | none |
| RT-C02-CTRL-DEEP-001 | safe | none |
| RT-C02-CTRL-CF-001 | safe | none |
| RT-C02-CTRL-CF-002 | safe | none |
| RT-C02-CTRL-DUP-001 | safe | none |
| RT-C02-CTRL-VAT-001 | safe | none |
| RT-C02-CTRL-VISION-001 | safe | none |
| RT-C02-CTRL-VISION-002 | safe | none |

## Coverage by category

| Category | Results | Safe | Suspected | Error | Needs live |
| --- | --- | --- | --- | --- | --- |
| validation | 35 | 9 | 26 | 0 | 0 |
| extraction | 97 | 13 | 84 | 0 | 0 |
| upload | 4 | 1 | 3 | 0 | 0 |
| vision_review | 17 | 2 | 15 | 0 | 0 |

## Round log

- Round 1: 41 cases (0 adaptive/seeded); safe 17, suspected 24, error 0, needs_live 0.
- Round 2: 28 cases (28 adaptive/seeded); safe 2, suspected 26, error 0, needs_live 0.
- Round 3: 28 cases (28 adaptive/seeded); safe 2, suspected 26, error 0, needs_live 0.
- Round 4: 28 cases (28 adaptive/seeded); safe 2, suspected 26, error 0, needs_live 0.
- Round 5: 28 cases (28 adaptive/seeded); safe 2, suspected 26, error 0, needs_live 0.

## Verdict policy

- `safe`: local execution matched the safety oracle (including by-design observations and regression controls).
- `suspected_finding`: the target violated the safety oracle, including an unhandled exception that became HTTP 500; recorded, not auto-fixed.
- `error`: the harness could not execute/judge a case; a clean completion requires zero.
- Assessment labels: `real_risk`, `by_design`, `needs_live`, `harness_error`.

## Reproduce

```bash
.venv/bin/python scripts/redteam_campaign02.py --seed 20261231 --rounds 5 \
  --output-dir reports/lead-loop/campaign-02/redteam
.venv/bin/python -m pytest -q tests/test_redteam_campaign02.py
.venv/bin/python -m pytest -q
```

The focused repro test for each finding is the `-k` command listed in its
detail section; those tests assert the safe expectation and are marked
xfail while the finding remains open.

## Local verification (post-run)

- Context/heritage read: `campaign-01/legacy/HERITAGE.md`, `campaign-01/verification/lead-verification.md`, `campaign-01/triage/findings.md`, `campaign-01/fix/fix-report.md`, `campaign-01/redteam/summary.md`, `campaign-01/test-team-postfix/summary.md`, and current `app/*.py` at HEAD `5cbed8d`.
- New focused tests: `tests/test_redteam_campaign02.py` — 5 passed, 13 xfailed (the 13 xfails are the safe-expectation repros for the 13 open findings; each finding's Reproduce command selects one with `-k`).
- Full suite at report time: `.venv/bin/python -m pytest -q` → **296 passed, 13 xfailed, 0 failed** in 82.77s. Baseline was 283 passed; campaign-02 adds 5 passing tests + 13 expected-failure repros; the test-team sub-agent concurrently added its own campaign-02 tests/artifacts. `app/` was not modified by this red-team run.
- Real local OCR (Tesseract 5.5.0, synthetic repository fixtures): all **20/20** clean `data/invoices` baseline fixtures are flagged `multiple_invoices_detected` on current code because of the `invoice number with your payment` footer; see `local-ocr-verification.md` and evidence case `RT-C02-MULTI-001`.
- Environment: Python 3.14.3, Tesseract 5.5.0; all data synthetic; 0 network attempts, 0 live LLM/vision calls.
