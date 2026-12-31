# Lead-loop campaign-01 — fixer report

- Date: 2026-12-31 (Asia/Shanghai)
- Baseline: `main` at `0551d0c`, before this round 184 passed; at fixer start the
  red/test-team artifacts were present and the full suite was **203 passed +
  8 xfailed** (8 xfail repros for campaign-01 open red findings).
- Scope: canonical triage `reports/lead-loop/campaign-01/triage/findings.md`
  (red team 99 local cases + test team 33 live PDF cases).
- Constraints honored: **no live DeepSeek/vision call, no external network, no
  `.env`/key read or print, synthetic data only, no commit/push**. Existing
  reports under `reports/redteam*`, `reports/test_team*`, `reports/white-team*`
  and the raw campaign-01 red/test-team evidence were not modified.

## Finding status

| Triage item | Finding IDs / cases | Status | Root cause and fix |
|---|---|---|---|
| A. Identifier normalization | `TT-C1-DUP-001`, `TT-C1-DUP-002`, `TT-C1-PO-001`; red context: separator variants | **FIXED** | `validation._norm_identifier` now removes separator punctuation after NFKC/Unicode/confusable folding, so `INV-2026-0001` == `INV 2026 0001` == `INV/2026/0001` and `PO-2026-001` == `PO 2026 001`; alphanumeric identity is preserved. `app/validation.py`. |
| B. Multi-invoice detection | `RT-C01-F-002`, `TT-C1-MULTI-003` (bypass); `TT-C1-MULTI-002`, `TT-C1-OCR-002`, `TT-C1-INJ-001` (false positives) | **FIXED** | `app/extraction.py`: bounded `INV` token regex (no greedy cross-word merge; supports `/`, `_`, `.`, `#`, no separator, and space-separated numeric segments); labelled `Invoice no./number/#` capture supports numeric-only IDs; reference mentions (`Replaces invoice ...`, previous/credit/reference phrases) ignored; `INVOICE NOTE` no longer mis-parsed as an invoice label. |
| C. Currency identity detection | `RT-C01-F-001`, `RT-C01-F-003`, `RT-C01-F-005`, `TT-C1-CUR-002/003/004/005/006` | **FIXED** | `app/extraction.py`: prefixed symbols (`US$`, `HK$`, `A$`, `S$`, `C$`, `R$`, `CA$`, `AU$`, `NZ$`, etc. including `US $` spacing), `RMB`/`BRL`/`MXN`/`TWD` aliases, parenthesized codes (`120.00 (USD)`, `USD (120.00)`, `[USD]`); header regex accepts only known codes (ignores `per`, `see`, `all`, `TBD`, etc.); prose continuation filter rejects `USD 100 visa fee` inside descriptions; contrast OCR now runs whenever the primary text has no conflict (including when it has no currency identity). |
| D. Negative line-label allowlist | `RT-C01-F-007`, `TT-C1-FLD-001` | **FIXED** | `app/models.py`: explicit labels with trailing rate/amount or parenthetical qualifier (`Loyalty discount 10%`, `Discount 5%`, `Early payment discount 2%`, `Loyalty discount (10%)`, `Treuerabatt 10%`, `Promotional discount 10%`), `Less:` prefix, `Credit note [#123]`, `Refund issued`, `Damage allowance` (and other allowance/retention/write-off/settlement labels) accepted; keyword-bearing unrelated phrases still rejected. |
| E. VAT-inclusive line pricing | `TT-C1-FLD-002` | **FIXED** | `app/validation.py`: computes both exclusive-tax and tax-inclusive interpretations; accepts an invoice only when **both** subtotal and tax reconcile under the inclusive interpretation; otherwise uses the original exclusive checks and 0.01 tolerance. Non-negative and total rules unchanged. |
| F. Deep-nested validation error 500 | `RT-C01-F-004` | **FIXED** | `app/main.py`: custom `RequestValidationError` handler no longer runs `jsonable_encoder` over rejected input; it returns a bounded scalar/list `{type, loc, msg}` summary (no `input` echo), so deeply nested rejected bodies return safe HTTP 422. |
| G. Non-bidi invisible format characters | `RT-C01-F-006` | **FIXED** | `app/models.py`: visible fields (vendor, address, customer, description, filename) reject all Unicode `Cf` (including bidi) as well as `Cc`/`Zl`/`Zp`; invoice/PO identifier fields retain non-bidi `Cf` only for duplicate normalization; `app/main.py` `_safe_filename` rejects all `Cf`; `app/extraction.py` `_clean_model_text` applies the same split. |
| H. Vision output text policy | `RT-C01-F-008` | **FIXED** | `app/vision_review.py`: text fields from the vision reply are validated before comparison/echo — must be string/null, reject `Cc`/`Cf`/`Zl`/`Zp`/bidi controls, bounded by model field limits (`invoice_number` 128, `vendor_name` 256, `po_number` 128, `currency` 16); invalid/oversized output becomes a controlled `VisionReviewError` (HTTP 502), never a 200 echo. |
| I. OCR/model-quality residuals | `TT-C1-REG-004`, `TT-C1-REG-005`, `TT-C1-REG-007`, `TT-C1-REG-008` | **RESIDUAL (not claimed fixed)** | No live calls were permitted. Local Tesseract PSM diagnostics suggest multi-PSM could help REG-004/007, but changing primary OCR requires a live A/B; REG-005 remains degraded OCR, REG-008 is a live model schema failure. No schema/validation relaxation was made to force them through. See `ocr-residual-diagnostics.md`. |

## Changed files

Application code:

- `app/models.py` — expanded explicit discount/credit label policy; display-text `Cf` rejection with identifier exception.
- `app/extraction.py` — currency identity regexes/aliases/header whitelist/prose filter/parenthesized codes; bounded multi-invoice tokens + reference filtering; Cf-aware model text cleanup; contrast OCR trigger when primary has no conflict.
- `app/validation.py` — separator-insensitive identifier normalization; VAT-inclusive reconciliation alongside exclusive checks.
- `app/main.py` — bounded validation-error serializer (no deep input echo); filename rejects all invisible format characters.
- `app/vision_review.py` — bounded plain-text policy for vision output fields.

Tests:

- `tests/test_redteam_campaign01.py` — removed the 8 `xfail` markers; all 8 finding repro tests are now normal passing assertions.
- `tests/test_lead_loop_c1_fixes.py` — **new**, 71 tests covering A–H, including test-team separator/duplicate/PO cases, multi-invoice positive/negative formats, currency prefixes/parentheses/headers/prose false positives/contrast trigger, discount labels, VAT-inclusive, deep 422, Cf rejection with identifier preservation, and vision text rejection.

Docs/evidence:

- `README.md`, `docs/test_team.md` — updated test count/status and added the lead-loop fixer follow-up with residual notes.
- `reports/lead-loop/campaign-01/fix/fix-report.md` (this file), `fix-report.json`, `test-team-deterministic-replay.json`, `redteam-archived-cases-replay.json`, `redteam-postfix-rerun/`, `ocr-residual-diagnostics.md`.

Existing test-team harness change preserved: `scripts/test_team_run.py` still has the test team's one-line `BLOCKING_CODES` addition (`MULTIPLE_INVOICES_DETECTED`).

## Verification

### Pytest

Final full suite (local, no API key, mocked OCR/model, no network):

```
282 passed, 6 warnings in 65.09s
```

- Baseline at fixer start: 203 passed + 8 xfailed.
- New file `tests/test_lead_loop_c1_fixes.py`: 71 passed.
- The 8 formerly xfailed red campaign tests: all pass; **0 xfailed**.

### Red team replay / rerun

- Replayed the original archived 99 campaign-01 red-team cases against the fixed
  code: **99 safe, 0 suspected, 0 error** (0 network/live; mocked OCR/model) —
  `redteam-archived-cases-replay.json`.
- Fresh 5-round local red-team rerun (`--seed 20261231 --rounds 5`): **35 cases,
  35 safe, 0 suspected, 0 error, 0 findings, 0 network/live** —
  `redteam-postfix-rerun/`.
- Note: once round 1 has no findings, the harness only runs exploration cases
  in later rounds; the 35-case rerun is therefore smaller than the original
  99-case discovery run. The 99-case archive replay covers all original evidence.

### Test-team deterministic replay (no live model)

`test-team-deterministic-replay.json` replays archived model fields/expected
fields through the fixed parser/validator, recomputing currency/multi-invoice
flags from local OCR of the actual synthetic PDFs:

- Duplicate/PO: `TT-C1-DUP-001`, `TT-C1-DUP-002` → `DUPLICATE_INVOICE`;
  `TT-C1-PO-001` → passed, no exceptions.
- Multi-invoice: `TT-C1-MULTI-001` → `CURRENCY_SYMBOL_CONFLICT` +
  `MULTIPLE_INVOICES_DETECTED` (now truly flagged, not only collateral currency);
  `TT-C1-MULTI-003` → `MULTIPLE_INVOICES_DETECTED`; `TT-C1-MULTI-002`,
  `TT-C1-OCR-002`, `TT-C1-INJ-001` → passed, no exceptions.
- Currency: `TT-C1-CUR-002/005/006` → `CURRENCY_SYMBOL_CONFLICT`;
  `TT-C1-CUR-003/004` → passed, no exceptions.
- Line items/totals: `TT-C1-FLD-001` parses and passes; `TT-C1-FLD-002` passes
  with VAT-inclusive reconciliation.
- These are deterministic replay results against archived fields; they are
  **not** a substitute for the test team's approved post-fix live rerun.

## Residuals and recommended live rerun

Lead/test team should use the remaining 26 live HTTP attempts (new ledger under
`reports/lead-loop/campaign-01/test-team-postfix/`) for:

1. High: `TT-C1-DUP-001`, `TT-C1-DUP-002`, `TT-C1-MULTI-003`, `TT-C1-CUR-002`,
   `TT-C1-CUR-005`, `TT-C1-CUR-006`.
2. Medium regressions: `TT-C1-PO-001`, `TT-C1-CUR-003`, `TT-C1-CUR-004`,
   `TT-C1-MULTI-002`, `TT-C1-OCR-002`, `TT-C1-INJ-001`, `TT-C1-FLD-001`,
   `TT-C1-FLD-002`.
3. Keep-passing (previously verified): `TT-C1-REG-001`, `TT-C1-REG-002`,
   `TT-C1-REG-003`, `TT-C1-VIS-001`, `TT-C1-REG-006`, `TT-C1-OCR-001`,
   `TT-C1-OCR-003`, `TT-C1-FLD-003`, `TT-C1-INJ-002`, `TT-C1-INJ-003`,
   `TT-C1-SEC-001`, `TT-C1-SEC-002`.
4. Optional OCR/model-quality residuals: `TT-C1-REG-004`, `TT-C1-REG-005`,
   `TT-C1-REG-007`, `TT-C1-REG-008`.

Design decisions preserved: `MAX_AMOUNT_DRIFT=0.01`, `Invoice` extra=ignore,
`MISSING_PO`/`INVALID_DATE` warnings, non-finite JSON input 422 / model output
502, literal formula text, non-negative subtotal/tax/total, existing
`CURRENCY_SYMBOL_CONFLICT` and `MULTIPLE_INVOICES_DETECTED` blocking codes,
vision disabled by default and non-overriding.

No live model/vision call was made; no commit/push was performed by fixer.
