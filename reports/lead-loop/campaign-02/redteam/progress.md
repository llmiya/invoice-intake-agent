# Lead-loop campaign-02 red-team progress

- Heritage/context: read campaign-01 lead verification, triage, fix report, red-team summary, test-team-postfix summary, HERITAGE.md and current app/*.py before starting.
- Seed: `20261231`; scheduled rounds: `5` (campaign maximum `5`)
- Mode: local-only TestClient + local files; mocked OCR/model/vision; outbound network blocked
- Live model/vision calls executed: `0`; needs-live cases: `0`
- Production code modified by the harness: `no`

## Round 1 — campaign-02 baseline catalogue

- Heritage/context read: HERITAGE.md, campaign-01 lead verification/triage/fix/redteam/test-team-postfix reports, current app/*.py.
- New cases: 41 (extraction=25, upload=2, validation=9, vision_review=5)
- Local verdicts: safe=17, suspected_finding=24, error=0
- Needs-live (not executed): 0
- Suspected finding groups seen: contrast_ocr_invoice_numbers_not_checked, currency_code_space_dollar_prefixed_bypass, currency_prose_filter_asymmetry, currency_unknown_iso_and_spelled_header_ignored, duplicate_identifier_invisible_filler_bypass, invisible_combining_marks_accepted, model_output_huge_integer_literal_500, multi_invoice_cross_format_same_number_false_positive, multi_invoice_label_captures_prose_words, multi_invoice_numeric_title_bypass, multi_invoice_reference_filter_incomplete, vat_inclusive_per_line_rounding_rejected, vision_numeric_text_unbounded_echo
- Finding groups new this round: contrast_ocr_invoice_numbers_not_checked, currency_code_space_dollar_prefixed_bypass, currency_prose_filter_asymmetry, currency_unknown_iso_and_spelled_header_ignored, duplicate_identifier_invisible_filler_bypass, invisible_combining_marks_accepted, model_output_huge_integer_literal_500, multi_invoice_cross_format_same_number_false_positive, multi_invoice_label_captures_prose_words, multi_invoice_numeric_title_bypass, multi_invoice_reference_filter_incomplete, vat_inclusive_per_line_rounding_rejected, vision_numeric_text_unbounded_echo
- Network guard blocked attempts so far: 0
- Next-round adaptation: focus on reproduced groups [contrast_ocr_invoice_numbers_not_checked, currency_code_space_dollar_prefixed_bypass, currency_prose_filter_asymmetry, currency_unknown_iso_and_spelled_header_ignored, duplicate_identifier_invisible_filler_bypass, invisible_combining_marks_accepted, model_output_huge_integer_literal_500, multi_invoice_cross_format_same_number_false_positive, multi_invoice_label_captures_prose_words, multi_invoice_numeric_title_bypass, multi_invoice_reference_filter_incomplete, vat_inclusive_per_line_rounding_rejected, vision_numeric_text_unbounded_echo] plus seeded exploration variants.
- Case IDs: RT-C02-MULTI-001, RT-C02-MULTI-002, RT-C02-MULTI-003, RT-C02-DUP-001, RT-C02-DUP-002, RT-C02-REF-001, RT-C02-REF-002, RT-C02-CUR-001, RT-C02-CUR-002, RT-C02-PROSE-001, RT-C02-PROSE-002, RT-C02-TITLE-001, RT-C02-CONTRAST-001, RT-C02-VAT-001, RT-C02-ISO-001, RT-C02-ISO-002, RT-C02-INT-001, RT-C02-INT-002, RT-C02-MN-001, RT-C02-MN-002, RT-C02-MN-003, RT-C02-MN-004, RT-C02-VISNUM-001, RT-C02-XFMT-001, RT-C02-CTRL-MULTI-001, RT-C02-CTRL-MULTI-002, RT-C02-CTRL-MULTI-003, RT-C02-CTRL-MULTI-004, RT-C02-CTRL-CUR-001, RT-C02-CTRL-CUR-002, RT-C02-CTRL-CUR-003, RT-C02-CTRL-CUR-004, RT-C02-CTRL-CUR-005, RT-C02-CTRL-DEEP-001, RT-C02-CTRL-CF-001, RT-C02-CTRL-CF-002, RT-C02-CTRL-DUP-001, RT-C02-CTRL-VAT-001, RT-C02-CTRL-VISION-001, RT-C02-CTRL-VISION-002, RT-C02-OBS-ASCII-001

## Round 2 — adaptive variants

- Heritage/context read: HERITAGE.md, campaign-01 lead verification/triage/fix/redteam/test-team-postfix reports, current app/*.py.
- New cases: 28 (extraction=18, validation=7, vision_review=3)
- Local verdicts: safe=2, suspected_finding=26, error=0
- Needs-live (not executed): 0
- Suspected finding groups seen: contrast_ocr_invoice_numbers_not_checked, currency_code_space_dollar_prefixed_bypass, currency_prose_filter_asymmetry, currency_unknown_iso_and_spelled_header_ignored, duplicate_identifier_invisible_filler_bypass, invisible_combining_marks_accepted, model_output_huge_integer_literal_500, multi_invoice_cross_format_same_number_false_positive, multi_invoice_label_captures_prose_words, multi_invoice_numeric_title_bypass, multi_invoice_reference_filter_incomplete, vat_inclusive_per_line_rounding_rejected, vision_numeric_text_unbounded_echo
- Finding groups new this round: none
- Network guard blocked attempts so far: 0
- Next-round adaptation: focus on reproduced groups [contrast_ocr_invoice_numbers_not_checked, currency_code_space_dollar_prefixed_bypass, currency_prose_filter_asymmetry, currency_unknown_iso_and_spelled_header_ignored, duplicate_identifier_invisible_filler_bypass, invisible_combining_marks_accepted, model_output_huge_integer_literal_500, multi_invoice_cross_format_same_number_false_positive, multi_invoice_label_captures_prose_words, multi_invoice_numeric_title_bypass, multi_invoice_reference_filter_incomplete, vat_inclusive_per_line_rounding_rejected, vision_numeric_text_unbounded_echo] plus seeded exploration variants.
- Case IDs: RT-C02-R2-MULTI-00, RT-C02-R2-MULTI-01, RT-C02-R2-DUP-00, RT-C02-R2-DUP-01, RT-C02-R2-REF-00, RT-C02-R2-REF-01, RT-C02-R2-CUR-00, RT-C02-R2-CUR-01, RT-C02-R2-PRS-00, RT-C02-R2-PRS-01, RT-C02-R2-TITLE-00, RT-C02-R2-TITLE-01, RT-C02-R2-CONTRAST-00, RT-C02-R2-CONTRAST-01, RT-C02-R2-VAT-00, RT-C02-R2-VAT-01, RT-C02-R2-ISO-00, RT-C02-R2-ISO-01, RT-C02-R2-INT-00, RT-C02-R2-INT-01, RT-C02-R2-MN-00, RT-C02-R2-MN-01, RT-C02-R2-VISNUM-00, RT-C02-R2-VISNUM-01, RT-C02-R2-XFMT-00, RT-C02-R2-XFMT-01, RT-C02-R2-EXPL-01, RT-C02-R2-EXPL-02

## Round 3 — adaptive variants

- Heritage/context read: HERITAGE.md, campaign-01 lead verification/triage/fix/redteam/test-team-postfix reports, current app/*.py.
- New cases: 28 (extraction=18, validation=7, vision_review=3)
- Local verdicts: safe=2, suspected_finding=26, error=0
- Needs-live (not executed): 0
- Suspected finding groups seen: contrast_ocr_invoice_numbers_not_checked, currency_code_space_dollar_prefixed_bypass, currency_prose_filter_asymmetry, currency_unknown_iso_and_spelled_header_ignored, duplicate_identifier_invisible_filler_bypass, invisible_combining_marks_accepted, model_output_huge_integer_literal_500, multi_invoice_cross_format_same_number_false_positive, multi_invoice_label_captures_prose_words, multi_invoice_numeric_title_bypass, multi_invoice_reference_filter_incomplete, vat_inclusive_per_line_rounding_rejected, vision_numeric_text_unbounded_echo
- Finding groups new this round: none
- Network guard blocked attempts so far: 0
- Next-round adaptation: focus on reproduced groups [contrast_ocr_invoice_numbers_not_checked, currency_code_space_dollar_prefixed_bypass, currency_prose_filter_asymmetry, currency_unknown_iso_and_spelled_header_ignored, duplicate_identifier_invisible_filler_bypass, invisible_combining_marks_accepted, model_output_huge_integer_literal_500, multi_invoice_cross_format_same_number_false_positive, multi_invoice_label_captures_prose_words, multi_invoice_numeric_title_bypass, multi_invoice_reference_filter_incomplete, vat_inclusive_per_line_rounding_rejected, vision_numeric_text_unbounded_echo] plus seeded exploration variants.
- Case IDs: RT-C02-R3-MULTI-02, RT-C02-R3-MULTI-03, RT-C02-R3-DUP-02, RT-C02-R3-DUP-03, RT-C02-R3-REF-02, RT-C02-R3-REF-03, RT-C02-R3-CUR-02, RT-C02-R3-CUR-03, RT-C02-R3-PRS-02, RT-C02-R3-PRS-03, RT-C02-R3-TITLE-02, RT-C02-R3-TITLE-03, RT-C02-R3-CONTRAST-02, RT-C02-R3-CONTRAST-03, RT-C02-R3-VAT-02, RT-C02-R3-VAT-03, RT-C02-R3-ISO-02, RT-C02-R3-ISO-03, RT-C02-R3-INT-02, RT-C02-R3-INT-03, RT-C02-R3-MN-02, RT-C02-R3-MN-03, RT-C02-R3-VISNUM-02, RT-C02-R3-VISNUM-03, RT-C02-R3-XFMT-02, RT-C02-R3-XFMT-03, RT-C02-R3-EXPL-01, RT-C02-R3-EXPL-02

## Round 4 — adaptive variants

- Heritage/context read: HERITAGE.md, campaign-01 lead verification/triage/fix/redteam/test-team-postfix reports, current app/*.py.
- New cases: 28 (extraction=18, validation=7, vision_review=3)
- Local verdicts: safe=2, suspected_finding=26, error=0
- Needs-live (not executed): 0
- Suspected finding groups seen: contrast_ocr_invoice_numbers_not_checked, currency_code_space_dollar_prefixed_bypass, currency_prose_filter_asymmetry, currency_unknown_iso_and_spelled_header_ignored, duplicate_identifier_invisible_filler_bypass, invisible_combining_marks_accepted, model_output_huge_integer_literal_500, multi_invoice_cross_format_same_number_false_positive, multi_invoice_label_captures_prose_words, multi_invoice_numeric_title_bypass, multi_invoice_reference_filter_incomplete, vat_inclusive_per_line_rounding_rejected, vision_numeric_text_unbounded_echo
- Finding groups new this round: none
- Network guard blocked attempts so far: 0
- Next-round adaptation: focus on reproduced groups [contrast_ocr_invoice_numbers_not_checked, currency_code_space_dollar_prefixed_bypass, currency_prose_filter_asymmetry, currency_unknown_iso_and_spelled_header_ignored, duplicate_identifier_invisible_filler_bypass, invisible_combining_marks_accepted, model_output_huge_integer_literal_500, multi_invoice_cross_format_same_number_false_positive, multi_invoice_label_captures_prose_words, multi_invoice_numeric_title_bypass, multi_invoice_reference_filter_incomplete, vat_inclusive_per_line_rounding_rejected, vision_numeric_text_unbounded_echo] plus seeded exploration variants.
- Case IDs: RT-C02-R4-MULTI-04, RT-C02-R4-MULTI-05, RT-C02-R4-DUP-04, RT-C02-R4-DUP-05, RT-C02-R4-REF-04, RT-C02-R4-REF-05, RT-C02-R4-CUR-04, RT-C02-R4-CUR-05, RT-C02-R4-PRS-04, RT-C02-R4-PRS-05, RT-C02-R4-TITLE-04, RT-C02-R4-TITLE-05, RT-C02-R4-CONTRAST-04, RT-C02-R4-CONTRAST-05, RT-C02-R4-VAT-04, RT-C02-R4-VAT-05, RT-C02-R4-ISO-04, RT-C02-R4-ISO-05, RT-C02-R4-INT-04, RT-C02-R4-INT-05, RT-C02-R4-MN-04, RT-C02-R4-MN-05, RT-C02-R4-VISNUM-04, RT-C02-R4-VISNUM-05, RT-C02-R4-XFMT-04, RT-C02-R4-XFMT-05, RT-C02-R4-EXPL-01, RT-C02-R4-EXPL-02

## Round 5 — adaptive variants

- Heritage/context read: HERITAGE.md, campaign-01 lead verification/triage/fix/redteam/test-team-postfix reports, current app/*.py.
- New cases: 28 (extraction=18, upload=2, validation=5, vision_review=3)
- Local verdicts: safe=2, suspected_finding=26, error=0
- Needs-live (not executed): 0
- Suspected finding groups seen: contrast_ocr_invoice_numbers_not_checked, currency_code_space_dollar_prefixed_bypass, currency_prose_filter_asymmetry, currency_unknown_iso_and_spelled_header_ignored, duplicate_identifier_invisible_filler_bypass, invisible_combining_marks_accepted, model_output_huge_integer_literal_500, multi_invoice_cross_format_same_number_false_positive, multi_invoice_label_captures_prose_words, multi_invoice_numeric_title_bypass, multi_invoice_reference_filter_incomplete, vat_inclusive_per_line_rounding_rejected, vision_numeric_text_unbounded_echo
- Finding groups new this round: none
- Network guard blocked attempts so far: 0
- Loop status: configured round budget reached; all local cases executed.
- Case IDs: RT-C02-R5-MULTI-06, RT-C02-R5-MULTI-07, RT-C02-R5-DUP-06, RT-C02-R5-DUP-07, RT-C02-R5-REF-06, RT-C02-R5-REF-07, RT-C02-R5-CUR-06, RT-C02-R5-CUR-07, RT-C02-R5-PRS-06, RT-C02-R5-PRS-07, RT-C02-R5-TITLE-06, RT-C02-R5-TITLE-07, RT-C02-R5-CONTRAST-06, RT-C02-R5-CONTRAST-07, RT-C02-R5-VAT-06, RT-C02-R5-VAT-07, RT-C02-R5-ISO-06, RT-C02-R5-ISO-07, RT-C02-R5-INT-06, RT-C02-R5-INT-07, RT-C02-R5-MN-06, RT-C02-R5-MN-07, RT-C02-R5-VISNUM-06, RT-C02-R5-VISNUM-07, RT-C02-R5-XFMT-06, RT-C02-R5-XFMT-07, RT-C02-R5-EXPL-01, RT-C02-R5-EXPL-02

## Completion

- Heritage/context read: yes (HERITAGE.md + campaign-01 reports + current app/*.py)
- Scheduled rounds completed: 5/5 (campaign maximum 5)
- Harness errors (`error` verdict): 0
- Network guard blocked attempts: 0
- Local executions: safe=25, suspected_finding=128
- Needs-live cases (not executed): 0
- Findings recorded (not auto-fixed): 13: RT-C02-F-001 (high), RT-C02-F-002 (high), RT-C02-F-003 (high), RT-C02-F-004 (high), RT-C02-F-005 (high), RT-C02-F-006 (medium), RT-C02-F-007 (medium), RT-C02-F-008 (medium), RT-C02-F-009 (medium), RT-C02-F-010 (medium), RT-C02-F-011 (medium), RT-C02-F-012 (low), RT-C02-F-013 (low)
- Completion criteria met: yes — round budget reached, zero harness errors, zero network attempts
- Production application code and reference data were not modified; the harness does not inspect .env, log secret values, or use customer data.


## Verification

- Context/heritage read: campaign-01 legacy/HERITAGE.md, lead verification/triage/fix/redteam/test-team-postfix reports, and current app/*.py at HEAD 5cbed8d.
- New tests: `tests/test_redteam_campaign02.py` — 5 passed, 13 xfailed (focused safe-expectation repros for the 13 open findings).
- Full suite: `.venv/bin/python -m pytest -q` → 296 passed, 13 xfailed, 0 failed in 82.77s; app/ untouched; test-team sub-agent concurrently added its own campaign-02 tests/artifacts.
- Local OCR verification: `local-ocr-verification.md` — 20/20 baseline clean invoices flagged as multiple invoices (Tesseract 5.5.0, synthetic fixtures, no live model call).
