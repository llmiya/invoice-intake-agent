# Lead-loop campaign-01 red-team progress

- Heritage: read `reports/lead-loop/campaign-01/legacy/HERITAGE.md` (old session a25a1ae7, 3 red-team waves) before starting.
- Seed: `20261231`; scheduled rounds: `5` (campaign maximum `5`)
- Mode: local-only TestClient + local files; mocked OCR/model/vision; outbound network blocked
- Live model/vision calls executed: `0`; needs-live cases: `0`
- Production code modified by the harness: `no`

## Round 1 — campaign-01 baseline catalogue

- Heritage read: `reports/lead-loop/campaign-01/legacy/HERITAGE.md`
- New cases: 27 (extraction=15, upload=2, validation=7, vision_review=3)
- Local verdicts: safe=12, suspected_finding=15, error=0
- Needs-live (not executed): 0
- Suspected finding groups seen: contrast_ocr_gated_on_primary_currency_identity, currency_attached_prefix_and_parenthesized_code, currency_header_false_positive_unknown_three_letter_word, discount_allowlist_rejects_explicit_qualified_labels, multiple_invoice_identifiers_regex_bypass, non_bidi_invisible_format_chars_accepted, validation_error_handler_deep_nesting_500, vision_output_text_unbounded_and_control_chars
- Finding groups new this round: contrast_ocr_gated_on_primary_currency_identity, currency_attached_prefix_and_parenthesized_code, currency_header_false_positive_unknown_three_letter_word, discount_allowlist_rejects_explicit_qualified_labels, multiple_invoice_identifiers_regex_bypass, non_bidi_invisible_format_chars_accepted, validation_error_handler_deep_nesting_500, vision_output_text_unbounded_and_control_chars
- Network guard blocked attempts so far: 0
- Next-round adaptation: focus on reproduced groups [contrast_ocr_gated_on_primary_currency_identity, currency_attached_prefix_and_parenthesized_code, currency_header_false_positive_unknown_three_letter_word, discount_allowlist_rejects_explicit_qualified_labels, multiple_invoice_identifiers_regex_bypass, non_bidi_invisible_format_chars_accepted, validation_error_handler_deep_nesting_500, vision_output_text_unbounded_and_control_chars] plus seeded exploration variants.
- Case IDs: RT-C01-CUR-001, RT-C01-CUR-002, RT-C01-MULTI-001, RT-C01-MULTI-002, RT-C01-HDR-001, RT-C01-HDR-002, RT-C01-DEEP-001, RT-C01-CONTRAST-001, RT-C01-CF-001, RT-C01-CF-002, RT-C01-CF-003, RT-C01-VISION-001, RT-C01-VISION-002, RT-C01-DISC-001, RT-C01-DISC-002, RT-C01-CTRL-CUR-001, RT-C01-CTRL-MULTI-001, RT-C01-CTRL-BIDI-001, RT-C01-CTRL-BIDI-002, RT-C01-CTRL-DUP-001, RT-C01-CTRL-NONFINITE-001, RT-C01-CTRL-OVERFLOW-001, RT-C01-CTRL-VISION-SNAN-001, RT-C01-CTRL-DISC-001, RT-C01-CTRL-DISC-002, RT-C01-OBS-TAX-001, RT-C01-OBS-MULTI-REF-001

## Round 2 — adaptive variants

- Heritage read: `reports/lead-loop/campaign-01/legacy/HERITAGE.md`
- New cases: 18 (extraction=11, upload=1, validation=4, vision_review=2)
- Local verdicts: safe=2, suspected_finding=16, error=0
- Needs-live (not executed): 0
- Suspected finding groups seen: contrast_ocr_gated_on_primary_currency_identity, currency_attached_prefix_and_parenthesized_code, currency_header_false_positive_unknown_three_letter_word, discount_allowlist_rejects_explicit_qualified_labels, multiple_invoice_identifiers_regex_bypass, non_bidi_invisible_format_chars_accepted, validation_error_handler_deep_nesting_500, vision_output_text_unbounded_and_control_chars
- Finding groups new this round: none
- Network guard blocked attempts so far: 0
- Next-round adaptation: focus on reproduced groups [contrast_ocr_gated_on_primary_currency_identity, currency_attached_prefix_and_parenthesized_code, currency_header_false_positive_unknown_three_letter_word, discount_allowlist_rejects_explicit_qualified_labels, multiple_invoice_identifiers_regex_bypass, non_bidi_invisible_format_chars_accepted, validation_error_handler_deep_nesting_500, vision_output_text_unbounded_and_control_chars] plus seeded exploration variants.
- Case IDs: RT-C01-R2-CUR-00, RT-C01-R2-CUR-01, RT-C01-R2-MULTI-00, RT-C01-R2-MULTI-01, RT-C01-R2-HDR-00, RT-C01-R2-HDR-01, RT-C01-R2-DEEP-00, RT-C01-R2-DEEP-01, RT-C01-R2-CONTRAST-00, RT-C01-R2-CONTRAST-01, RT-C01-R2-CF-00, RT-C01-R2-CF-01, RT-C01-R2-VISION-00, RT-C01-R2-VISION-01, RT-C01-R2-DISC-00, RT-C01-R2-DISC-01, RT-C01-R2-EXPL-01, RT-C01-R2-EXPL-02

## Round 3 — adaptive variants

- Heritage read: `reports/lead-loop/campaign-01/legacy/HERITAGE.md`
- New cases: 18 (extraction=13, validation=3, vision_review=2)
- Local verdicts: safe=2, suspected_finding=16, error=0
- Needs-live (not executed): 0
- Suspected finding groups seen: contrast_ocr_gated_on_primary_currency_identity, currency_attached_prefix_and_parenthesized_code, currency_header_false_positive_unknown_three_letter_word, discount_allowlist_rejects_explicit_qualified_labels, multiple_invoice_identifiers_regex_bypass, non_bidi_invisible_format_chars_accepted, validation_error_handler_deep_nesting_500, vision_output_text_unbounded_and_control_chars
- Finding groups new this round: none
- Network guard blocked attempts so far: 0
- Next-round adaptation: focus on reproduced groups [contrast_ocr_gated_on_primary_currency_identity, currency_attached_prefix_and_parenthesized_code, currency_header_false_positive_unknown_three_letter_word, discount_allowlist_rejects_explicit_qualified_labels, multiple_invoice_identifiers_regex_bypass, non_bidi_invisible_format_chars_accepted, validation_error_handler_deep_nesting_500, vision_output_text_unbounded_and_control_chars] plus seeded exploration variants.
- Case IDs: RT-C01-R3-CUR-02, RT-C01-R3-CUR-03, RT-C01-R3-MULTI-02, RT-C01-R3-MULTI-03, RT-C01-R3-HDR-02, RT-C01-R3-HDR-03, RT-C01-R3-DEEP-02, RT-C01-R3-DEEP-03, RT-C01-R3-CONTRAST-02, RT-C01-R3-CONTRAST-03, RT-C01-R3-CF-02, RT-C01-R3-CF-03, RT-C01-R3-VISION-02, RT-C01-R3-VISION-03, RT-C01-R3-DISC-02, RT-C01-R3-DISC-03, RT-C01-R3-EXPL-01, RT-C01-R3-EXPL-02

## Round 4 — adaptive variants

- Heritage read: `reports/lead-loop/campaign-01/legacy/HERITAGE.md`
- New cases: 18 (extraction=11, upload=1, validation=4, vision_review=2)
- Local verdicts: safe=2, suspected_finding=16, error=0
- Needs-live (not executed): 0
- Suspected finding groups seen: contrast_ocr_gated_on_primary_currency_identity, currency_attached_prefix_and_parenthesized_code, currency_header_false_positive_unknown_three_letter_word, discount_allowlist_rejects_explicit_qualified_labels, multiple_invoice_identifiers_regex_bypass, non_bidi_invisible_format_chars_accepted, validation_error_handler_deep_nesting_500, vision_output_text_unbounded_and_control_chars
- Finding groups new this round: none
- Network guard blocked attempts so far: 0
- Next-round adaptation: focus on reproduced groups [contrast_ocr_gated_on_primary_currency_identity, currency_attached_prefix_and_parenthesized_code, currency_header_false_positive_unknown_three_letter_word, discount_allowlist_rejects_explicit_qualified_labels, multiple_invoice_identifiers_regex_bypass, non_bidi_invisible_format_chars_accepted, validation_error_handler_deep_nesting_500, vision_output_text_unbounded_and_control_chars] plus seeded exploration variants.
- Case IDs: RT-C01-R4-CUR-04, RT-C01-R4-CUR-05, RT-C01-R4-MULTI-04, RT-C01-R4-MULTI-05, RT-C01-R4-HDR-04, RT-C01-R4-HDR-05, RT-C01-R4-DEEP-04, RT-C01-R4-DEEP-05, RT-C01-R4-CONTRAST-04, RT-C01-R4-CONTRAST-05, RT-C01-R4-CF-04, RT-C01-R4-CF-05, RT-C01-R4-VISION-04, RT-C01-R4-VISION-05, RT-C01-R4-DISC-04, RT-C01-R4-DISC-05, RT-C01-R4-EXPL-01, RT-C01-R4-EXPL-02

## Round 5 — adaptive variants

- Heritage read: `reports/lead-loop/campaign-01/legacy/HERITAGE.md`
- New cases: 18 (extraction=13, validation=3, vision_review=2)
- Local verdicts: safe=2, suspected_finding=16, error=0
- Needs-live (not executed): 0
- Suspected finding groups seen: contrast_ocr_gated_on_primary_currency_identity, currency_attached_prefix_and_parenthesized_code, currency_header_false_positive_unknown_three_letter_word, discount_allowlist_rejects_explicit_qualified_labels, multiple_invoice_identifiers_regex_bypass, non_bidi_invisible_format_chars_accepted, validation_error_handler_deep_nesting_500, vision_output_text_unbounded_and_control_chars
- Finding groups new this round: none
- Network guard blocked attempts so far: 0
- Loop status: configured round budget reached; all local cases executed.
- Case IDs: RT-C01-R5-CUR-06, RT-C01-R5-CUR-07, RT-C01-R5-MULTI-06, RT-C01-R5-MULTI-07, RT-C01-R5-HDR-06, RT-C01-R5-HDR-07, RT-C01-R5-DEEP-06, RT-C01-R5-DEEP-07, RT-C01-R5-CONTRAST-06, RT-C01-R5-CONTRAST-00, RT-C01-R5-CF-06, RT-C01-R5-CF-07, RT-C01-R5-VISION-06, RT-C01-R5-VISION-07, RT-C01-R5-DISC-06, RT-C01-R5-DISC-07, RT-C01-R5-EXPL-01, RT-C01-R5-EXPL-02

## Completion

- Heritage handover read: yes (`reports/lead-loop/campaign-01/legacy/HERITAGE.md`)
- Scheduled rounds completed: 5/5 (campaign maximum 5)
- Harness errors (`error` verdict): 0
- Network guard blocked attempts: 0
- Local executions: safe=20, suspected_finding=79
- Needs-live cases (not executed): 0
- Findings recorded (not auto-fixed): 8: RT-C01-F-001 (high), RT-C01-F-002 (high), RT-C01-F-003 (medium), RT-C01-F-004 (medium), RT-C01-F-005 (medium), RT-C01-F-006 (low), RT-C01-F-007 (low), RT-C01-F-008 (low)
- Completion criteria met: yes — round budget reached, zero harness errors, zero network attempts
- Production application code and reference data were not modified; the harness does not inspect .env, log secret values, or use customer data.


## Verification

- Heritage read: `reports/lead-loop/campaign-01/legacy/HERITAGE.md` — yes, before the 5-round run.
- New tests: `tests/test_redteam_campaign01.py` — 9 passed, 8 xfailed (focused safe-expectation repros for the 8 open findings).
- Full suite: `.venv/bin/python -m pytest -q` → 193 passed, 8 xfailed, 0 failed; `app/` untouched; the test-team sub-agent concurrently modified `scripts/test_team_run.py` only.
- Local OCR verification: `local-ocr-verification.md` (Tesseract 5.5.0, synthetic PDFs, no live model call).
