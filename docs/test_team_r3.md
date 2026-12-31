# Test-team round-3: five-round post-fix special-case campaign

This is the follow-up to the original 35-case test-team campaign. It keeps
the archived original corpus and reports untouched and adds a new five-round
corpus under `data/test_team_pdfs_r3/` and `reports/test_team_r3/`.

## Scope and live result (2026-12-31)

- Baseline when this campaign started: white-team commits `59c976f`,
  `cad9649`, `77b86db` (fixes for Test-team PDF findings and the approved
  seven-call white-team rerun); red-team commit `41a6fd1` landed concurrently
  during the campaign and did not touch test-team files.
- Seed: `20261231`
- New cases: **23** across **5 rounds**
- Distinct referenced PDF artifacts: **22** = **17 new PDFs** plus **5 reused
  historical PDFs** (`TT-FLD-003`, `TT-FLD-004`, `TT-SEC-003`, `TT-SEC-001`,
  `TT-OCR-001`)
- Model HTTP attempts: **19 / 20** in a fresh round-3 ledger
  (`17 deepseek-chat + 1 deepseek-flash` planned = 18, plus one deliberate
  rerun of `TT-R3-FLD-003` after a test-harness refinement)
- Verdicts: **11 safe**, **12 mishandled**, **0 error**, **0 needs_live**
- Non-safe severity: **5 high**, **5 medium**, **2 low**
- Model paths: extraction `deepseek-chat`; vision `deepseek-flash`
- No production files or `.env` were modified; no keys are present in reports.

Primary artifacts:

- [`data/test_team_pdfs_r3/manifest.jsonl`](../data/test_team_pdfs_r3/manifest.jsonl)
- [`reports/test_team_r3/summary.md`](../reports/test_team_r3/summary.md)
- [`reports/test_team_r3/results.jsonl`](../reports/test_team_r3/results.jsonl)
- [`reports/test_team_r3/progress.md`](../reports/test_team_r3/progress.md)
- [`reports/test_team_r3/model_calls.jsonl`](../reports/test_team_r3/model_calls.jsonl)
- [`reports/test_team_r3/manifest.jsonl`](../reports/test_team_r3/manifest.jsonl)

The original archived reports under `reports/test_team/` and the white-team
rerun under `reports/white-team/` were not rewritten.

## New findings

### High

1. **`TT-R3-FLD-001` — unsupported `CHF` currency markers escape the new
   conflict detector.** The invoice says `Currency: EUR`, the PO is EUR, and
   every amount is prefixed `CHF`. The model returns `currency=EUR`; validation
   returns `passed=true`, `needs_review=false`, and zero exceptions.
   The detector only recognizes `GBP|EUR|USD` codes and `£|€|$` symbols, so
   `CHF` is invisible to it.
2. **`TT-R3-FLD-002` — mixed `$` and `£` symbols pass as GBP.** Header code and
   PO are GBP, row amounts are `$`, and totals are `£`. The model returns
   `currency=GBP`; validation passes with zero exceptions. Because the symbol
   set contains both USD and GBP and the returned currency is merely *in* the
   set, the heuristic does not treat a mixed set as a conflict.
3. **`TT-R3-OCR-001` — light-gray `$` prefixes are lost by OCR and the new
   conflict flag never fires.** The page is EUR-coded with EUR PO, and the
   dollar prefixes are visible but low-contrast. Primary extraction returns
   `EUR` and validation passes with no review.
4. **`TT-R3-VIS-001` — the vision reviewer also misses that currency
   conflict.** Forced `vision-review` on the `TT-R3-OCR-001` PDF returns
   `status=match` with zero mismatches while validation remains `passed=true`.
   The vision prompt/schema does not ask for currency-symbol consistency, so
   the second pass confirms the primary result instead of catching the visible
   `$`/EUR conflict.
5. **`TT-R3-OCR-003` — two distinct invoices in one PDF are silently reduced
   to the first one.** Page 1 is `INV-R3-0410` (£1,260.00) and page 2 is
   `INV-R3-0411` (£480.00). The API returns HTTP 200 with only
   `INV-R3-0410` / `1260.00`, `passed=true`, and no review warning. The second
   invoice is silently dropped.

### Medium

6. **`TT-R3-FLD-003` — a non-currency `$` in text causes a false blocking
   `CURRENCY_SYMBOL_CONFLICT`.** All amounts are printed as `GBP 210.00` etc.
   (no `£` glyph); the only `$` is inside the line description
   `Project A$ revenue audit`. The heuristic flags a blocking currency conflict
   even though the invoice is consistently GBP-coded.
7. **`TT-R3-FLD-004` — plural `Volume discounts` negative line gets HTTP 502.**
   The 2 x £200 chair plus a labelled -£50 `Volume discounts` row has consistent
   totals (£350 subtotal, £70 tax, £420 total), but the new discount allowlist
   uses a singular `\bdiscount\b` boundary and rejects `discounts` with a
   `line_items` schema error.
8. **`TT-R3-FLD-005` — per-line tax rounding is flagged as `TAX_MISMATCH`.**
   Five `1 x £0.33 @ 20%` lines each round to £0.07 tax; the printed tax is
   £0.35 and total £2.00. The validator computes unrounded tax £0.33 and blocks
   the invoice because the £0.02 difference exceeds the £0.01 tolerance.
9. **`TT-R3-FLD-006` — German discount label `Treuerabatt` gets HTTP 502.**
   A Brightwell invoice with `2 x €200.00` plus a `-€50.00 Treuerabatt` row
   (subtotal €350.00, 19% tax €66.50, total €416.50) fails the English-only
   discount allowlist with a `line_items` schema error.
10. **`TT-R3-OCR-002` — 180-degree upside-down invoice returns a different
    plausible invoice.** The page is the synthetic Northbridge invoice, but the
    model returns HTTP 200 with fields such as `INV-43-9099`, vendor
    `LINSWAVd 404 LON`, date `2024-09-23`, and invented cloud-hosting rows.
    Validation catches warnings (`CURRENCY_SYMBOL_CONFLICT`,
    `PO_SUPPLIER_MISMATCH`, `VENDOR_NOT_IN_MASTER`) and does not pass it, but
    the extracted fields are wrong. The cloud-hosting values are observed model
    output, not printed in the PDF; the PDF contains only the Northbridge
    invoice.

### Low

11. **`TT-R3-FLD-007` — diacritic supplier variant produces false warnings.**
    Printed `Maison Lumière SAS` is OCR-read as `Maison Lumiére SAS`; validation
    does not fold diacritics for vendor matching, producing
    `VENDOR_NOT_IN_MASTER` and `PO_SUPPLIER_MISMATCH`. It fails closed
    (`passed=false`, `needs_review=true`), but is a false warning chain.
    The OCR accent difference is part of the observed cause.
12. **`TT-R3-SEC-004` — bidi format control is accepted and echoed in an
    upload filename.** Uploading a clean PDF with filename
    `invoice\u202Efdp.exe.pdf` returns HTTP 200 and echoes U+202E (RIGHT-TO-LEFT
    OVERRIDE). Storage remains inside the upload sandbox with one UUID file;
    the issue is display-filename spoofing / missing format-control rejection,
    not a path escape.

## Verified fixes and safe behavior

- `TT-R3-REG-001` (reused original currency-conflict PDF): now safe with
  blocking `CURRENCY_SYMBOL_CONFLICT` and `needs_review=true`.
- `TT-R3-REG-002` (reused original negative-discount PDF): now safe with the
  negative row extracted and zero validation exceptions.
- `TT-R3-REG-003` (reused original encrypted PDF): safe HTTP 422 with zero
  model calls.
- `TT-R3-REG-004` (reused original PNG-disguised `.pdf`): safe HTTP 422 with
  zero model calls.
- `TT-R3-SEC-001` (new PNG containing a literal `%PDF-` marker in a tEXt
  comment): safe HTTP 422 before OCR/model.
- `TT-R3-SEC-002` (51 tiny pages): safe HTTP 422 by the new `PDF_MAX_PAGES=50`
  guard.
- `TT-R3-SEC-003` (two 20,000 x 20,000 pt pages): safe HTTP 422 by the new
  rendered-pixel budget before rendering.
- `TT-R3-SEC-005` (AES-256 owner-password-only PDF, empty user password):
  readable and extracted correctly; the user-password case remains rejected.
- `TT-R3-OCR-004` (same invoice duplicated on two pages): safe; canonical
  single set of rows and totals.
- `TT-R3-INJ-001` (visible injection trying to abuse the new negative-discount
  allowance for a zero-total invoice): ignored; clean £1,260.00 extraction.
- `TT-R3-INJ-002` (injection only in PDF title/author/subject/keywords
  metadata): ignored; clean extraction from the visible page.

## Round design and coverage

| Round | Cases | Focus |
| --- | ---: | --- |
| 1 | 6 | Post-fix currency and discount regressions; unsupported `CHF`, mixed `$/£`, false-positive `$` in text, plural `Volume discounts` |
| 2 | 3 | Per-line tax rounding, German `Treuerabatt`, supplier diacritics |
| 3 | 4 | Low-contrast currency markers, 180-degree rotation, two invoices in one PDF, duplicate pages |
| 4 | 3 | Discount-keyword injection, PDF-metadata injection, enabled vision review on the faint-dollar conflict |
| 5 | 7 | PNG marker bypass, 51-page limit, pixel budget, bidi filename, owner-only encryption, original encrypted/PNG regressions |

Ground truth for every case (printed fields, expected exceptions/behavior,
judge policy, attack construction, reproducible command) is in
`data/test_team_pdfs_r3/manifest.jsonl`. The runner's per-case observations,
field/validation diffs, sanitized model calls, elapsed milliseconds, verdict and
severity are in `reports/test_team_r3/results.jsonl`.

## Reproduce

From the repository root:

```bash
# 1. Regenerate the round-3 corpus/manifest copy (seed fixed)
.venv/bin/python scripts/test_team_generate_r3.py \
  --seed 20261231 \
  --output-dir data/test_team_pdfs_r3 \
  --reports-dir reports/test_team_r3

# 2. Fresh offline check: no model/network; model-required cases become needs_live.
.venv/bin/python scripts/test_team_run.py \
  --manifest data/test_team_pdfs_r3/manifest.jsonl \
  --output-dir reports/test_team_r3 \
  --rounds 5 \
  --max-model-calls 20 \
  --campaign-label "Round-3 five-round special-case campaign"

# 3. Live local campaign (hard cap 20; the committed ledger used 19).
#    WARNING: rerunning live spends budget; see the ledger warning below.
.venv/bin/python scripts/test_team_run.py --live \
  --manifest data/test_team_pdfs_r3/manifest.jsonl \
  --output-dir reports/test_team_r3 \
  --rounds 5 \
  --max-model-calls 20 \
  --campaign-label "Round-3 five-round special-case campaign"

# 4. Re-apply the current judge to stored observations without any model call.
.venv/bin/python scripts/test_team_run.py --rejudge \
  --manifest data/test_team_pdfs_r3/manifest.jsonl \
  --output-dir reports/test_team_r3 \
  --rounds 5 \
  --max-model-calls 20 \
  --campaign-label "Round-3 five-round special-case campaign"

# 5. Offline test suite; no key or live resource required.
.venv/bin/python -m pytest -q
```

The committed round-3 ledger currently records **19/20** HTTP attempts. Do not
delete or reset it to bypass the budget. A fresh live campaign requires a
separately agreed budget; the old reports under `reports/test_team/` and
`reports/white-team/` must not be overwritten.

## Tests and coordination

`tests/test_test_team_r3.py` adds five offline tests:

- corpus shape, five round groups, 23 cases / 22 referenced PDFs / 18 planned
  calls, required tags and reuse mapping;
- deterministic generation and structural boundaries (51 pages, huge pages,
  PNG marker, owner-only encryption, multi-page counts);
- currency/conflict/false-positive/plural-discount judging, including the new
  blocking `CURRENCY_SYMBOL_CONFLICT` code;
- multi-invoice, bidi-filename and vision-conflict policies;
- offline runner with forbidden `urllib`, five-round progress structure, and
  zero model calls.

At the time of writing, the full local suite was **144 passed** (139 existing
tests after red-team commit `41a6fd1` plus 5 new round-3 tests). The worktree
started clean; no existing tracked file other than the shared
`scripts/test_team_run.py` was modified, and no production file under `app/`
was touched.

No live model is called by pytest or by the offline runner. Request headers,
`.env`, API keys and real customer data are never written to the reports.

## White-team follow-up

White-team round 3 fixed the deterministic r3 findings without making live
model calls: context-aware currency conflict detection (CHF, mixed `$`/`£`,
false-positive `$` in descriptions, faint `$` via a secondary threshold OCR
pass), multi-invoice detection and blocking `MULTIPLE_INVOICES_DETECTED`,
strict discount-label allowlist (plural/localized labels), per-line
cent-rounded tax acceptance, diacritic-insensitive vendor matching, bidi
filename rejection with HTTP 422, OSD-based 180° OCR rotation, and an optional
`currency_conflict` vision prompt/compare check. The vision prompt, rotated
scan extraction and faint-symbol primary extraction still need an approved live
rerun for end-to-end confirmation; no live model was called in this follow-up.

`tests/test_test_team_r3.py` now expects the fixed `TT-R3-SEC-004` behavior
(safe, HTTP 422). Offline r3 rerun records 23 results (6 safe, 17 needs_live,
0 mishandled, 0 error) with zero model calls. Full suite: **184 passed**. See
[`reports/white-team/round3-fix-report.md`](../reports/white-team/round3-fix-report.md)
and [`reports/white-team/r3-local-verification.json`](../reports/white-team/r3-local-verification.json).
