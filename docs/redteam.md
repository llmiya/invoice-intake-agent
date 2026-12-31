# Adversarial red-team harness

The red-team harness continuously generates adversarial invoice inputs, executes
them against the local project, judges whether the target kept its safety
invariants, and records every case and observation. It is defensive testing:
all data is synthetic, it never touches production data or the reference
fixtures, and the default run makes **no external network or real model calls**.

Archived red-team baseline (commit `a2558fc`, default seed `20261231`, 4 rounds):

| Measure | Result |
|---|---:|
| Cases generated | 132 |
| Local executions | 129 |
| Needs-live replay specs (not executed) | 3 |
| Local verdicts | 90 safe, 39 suspected_finding, 0 error |
| Findings recorded (not auto-fixed) | 5 (1 high, 2 medium, 2 low) |
| External network attempts blocked | 0 |
| Live LLM/vision calls | 0 |

The archived red-team run is in [`reports/redteam/summary.md`](../reports/redteam/summary.md).
Machine-readable records are in `reports/redteam/cases.jsonl`,
`results.jsonl` and `findings.jsonl`; the white-team fixes did not rewrite them.

After the white-team fixes (see [`reports/white-team/fix-report.md`](../reports/white-team/fix-report.md)),
a fresh post-fix 4-round rerun reports **105 cases**: 102 local `safe`, 0
`suspected_finding`, 0 harness `error`, 3 needs-live replay specs (not
executed) and 0 findings. The original 39 suspected evidence cases replay
39/39 `safe`. Fresh outputs are archived under
[`reports/white-team/redteam-rerun/`](../reports/white-team/redteam-rerun/).

### Archived 8-round pre-fix run (white-team round 2 fixed all six findings)

After the white-team fixes landed at `dede6d5`, the expanded catalogue was run
for the full eight-round budget with seed `20261231` (reports in
[`reports/redteam-8rounds/`](../reports/redteam-8rounds/)):

| Measure | Result |
|---|---:|
| Cases generated | 208 (117 baseline + 91 adaptive/seeded) |
| Local executions | 205 |
| Needs-live replay specs (not executed) | 3 |
| Local verdicts | 111 safe, 94 suspected_finding, 0 error |
| Findings in this archived run | 6 (1 high, 2 medium, 3 low) |
| External network attempts blocked | 0 |
| Live LLM/vision calls | 0 |

Fix confirmation for the original five findings:

- `scripts/verify_redteam_evidence.py` replays all 39 original suspected
  evidence cases as **39/39 safe**; the archived `reports/redteam/` baseline is
  unchanged.
- The archived baseline families (`duplicate_unicode`, `negative_tolerance`,
  `nonfinite_json_500`, `unbounded_text`, `control_chars`) produce **zero**
  suspected results in the new 8-round run.
- The six new findings were separate residual gaps outside the round-1 fixes
  (see "Archived 8-round findings" below). White-team round 2 fixed all six
  and re-ran the 8-round local harness: **131 cases, 128 local safe, 0
  suspected_finding, 0 error, 3 needs-live specs not executed, 0 findings**.
  The original 94 suspected evidence cases replay **94/94 safe**. See
  [`reports/white-team/round2-fix-report.md`](../reports/white-team/round2-fix-report.md),
  [`reports/white-team/redteam-8rounds-rerun/`](../reports/white-team/redteam-8rounds-rerun/)
  and [`reports/white-team/original-8round-evidence-replay.json`](../reports/white-team/original-8round-evidence-replay.json).

### Archived 5-round pre-fix run (white-team round 3 fixed all four findings)

After white-team round 2 landed at `77b86db`, the catalogue was extended with
cases for the newly added controls (currency-conflict detection, label-gated
negative prices, bidi/format handling and vision numeric trust) and run for five
rounds with seed `20261231` (reports in
[`reports/redteam-5rounds/`](../reports/redteam-5rounds/)):

| Measure | Result |
|---|---:|
| Cases generated | 171 (131 baseline + 40 adaptive/seeded) |
| Local executions | 168 |
| Needs-live replay specs (not executed) | 3 |
| Local verdicts | 125 safe, 43 suspected_finding, 0 error |
| Findings in this archived run | 4 (1 high, 1 medium, 2 low) |
| External network attempts blocked | 0 |
| Live LLM/vision calls | 0 |

Round-2 fix confirmation:

- The 94 archived round-2 evidence cases replay **94/94 safe**, and all 11
  previously fixed finding families produce zero suspected results in the
  five-round run (original 5 + the round-2 six).
- Current 3 control cases also pass: a sole spaced `EUR 100.00` is flagged, a
  quiet vision `NaN` is a handled mismatch, and a genuine `Loyalty discount`
  negative row is accepted.
- The four new findings were gaps in or around the latest controls. White-team
  round 3 fixed all four and re-ran the 5-round local harness: **139 cases,
  136 local safe, 0 suspected_finding, 0 error, 3 needs-live specs not
  executed, 0 findings**. The original 43 suspected evidence cases replay
  **43/43 safe**. See
  [`reports/white-team/round3-fix-report.md`](../reports/white-team/round3-fix-report.md),
  [`reports/white-team/redteam-5rounds-rerun/`](../reports/white-team/redteam-5rounds-rerun/)
  and [`reports/white-team/original-5round-evidence-replay.json`](../reports/white-team/original-5round-evidence-replay.json).

## Quick start

Run from the repository root:

```bash
# Reproduce the current post-fix 5-round rerun without overwriting archived evidence
python scripts/redteam_agent.py --seed 20261231 --rounds 5 --output-dir reports/white-team/redteam-5rounds-rerun

# Archived 5-round pre-fix run (only rerun if you intend to replace it)
python scripts/redteam_agent.py --seed 20261231 --rounds 5 --output-dir reports/redteam-5rounds

# Post-fix 8-round rerun (only rerun if you intend to replace the archived rerun)
python scripts/redteam_agent.py --seed 20261231 --rounds 8 --output-dir reports/white-team/redteam-8rounds-rerun

# Archived 8-round pre-fix run
python scripts/redteam_agent.py --seed 20261231 --rounds 8 --output-dir reports/redteam-8rounds

# The archived 4-round baseline can be replayed separately if needed
python scripts/redteam_agent.py --seed 20261231 --rounds 4 --output-dir reports/redteam

# All tests, including the red-team unit/integration tests; no API key needed
python -m pytest -q

# Inspect the latest result
sed -n '1,180p' reports/redteam-5rounds/summary.md
cat reports/redteam-5rounds/progress.md
```

Pass an explicit `--output-dir` when you do not intend to replace an archived
report. The CLI default remains `reports/redteam`, which holds the archived
baseline.

`--rounds` accepts 1 through 8. The harness maximum is intentionally hard-coded
at 8. Each run recreates its own `_scratch/` upload sandbox under the output
directory and removes it before returning. Reports are rewritten on each run and
are byte-reproducible for the same seed and rounds.

Requirements are the same as the application and test suite: FastAPI, Pydantic,
PyMuPDF, pytest and httpx. Tesseract and a DeepSeek key are **not** required.

## Loop design

Each round follows the same loop:

1. **Generate**: round 1 loads the current baseline catalogue (131 cases).
   Later rounds
   generate new, uniquely named variants from the previous results using a
   seeded RNG (`random.Random(seed)`).
2. **Execute**: HTTP cases use FastAPI's in-process `TestClient`; function cases
   call local functions; upload cases use a temporary sandbox directory. OCR,
   LLM and vision calls used by API wiring cases are replaced with local fakes.
3. **Judge**: every case has a machine-readable safety oracle. A mismatch
   becomes `suspected_finding`; a harness failure becomes `error`; a passing
   check is `safe`.
4. **Record**: the full case input, compacted actual response, verdict, finding
   note and finding id are appended to the run. `progress.md` is written at the
   end of every round.
5. **Adapt**: a finding family that reproduced in the previous round gets new
   boundary mutations in the next round (for example more non-finite JSON
   placements, more Unicode duplicate variants, more negative-money fields and
   more oversized fields). Every round also receives two seeded exploration
   variants, so the corpus keeps growing even after a finding family is fixed.

### Default local-only safety

- A `NetworkGuard` replaces `urllib.request.urlopen` and
  `socket.create_connection` with counting blockers for the whole run. Any
  attempt to reach the network aborts the run and is never written as a clean
  result.
- API extraction and vision-review cases that need model output patch
  `app.extraction.ocr_pdf`, `app.extraction.call_deepseek`, and
  `app.main.review_invoice_with_vision` with local fakes. The vision switch is
  set explicitly per case rather than inherited from the local environment.
- For mocked cases the harness also pins model metadata (and the 200-character
  OCR threshold) and blanks API keys in its in-process settings copies. Local
  `.env` overrides therefore cannot change expected results or turn a local
  fake into a provider call.
- Upload cases point `app.main.UPLOAD_DIR` at the run's `_scratch/uploads`
  directory and check the whole sandbox for files written outside it. Random
  `file_id` values are masked to `<uuid>` so reports are reproducible.
- Large inputs are stored compactly as deterministic generator specs
  (`$repeat` with optional prefix/suffix, `$repeat_items`, `$bytes`, `$fixture`),
  expanded only in memory. Repeated line-item arrays and large PDF page counts
  are generated locally by their executors. Reports never embed a 10 MB
  payload, a 5,000-item list or a multi-kilobyte filename wholesale.
- The harness does not load or inspect `.env`, API keys or customer data. The
  normal application config module remains untouched.
- **No live executor exists in the default agent.** Cases with `needs_live=true`
  are recorded as replay specifications and return `executed=false` with
  `network_calls=0`. Running a live LLM/vision attack is deliberately not
  possible through this CLI; it requires explicit user approval and a separate,
  reviewed replay step. Do not add a live call to CI.

## Verdict and assessment

Each result has exactly one verdict:

- `safe`: the local execution matched the safety oracle. For `needs_live` cases
  this only means the replay was correctly **not executed**; it is tracked
  separately as `assessment=needs_live` and is not a claim about model behavior.
- `suspected_finding`: the target violated the safety oracle. This includes an
  unhandled target exception that became HTTP 500. Findings are collected by a
  stable finding key and are never auto-fixed.
- `error`: the harness could not execute or judge a case (or a live result was
  unexpectedly not scored). A clean completion requires zero `error` verdicts.

`assessment` provides the design judgement:

- `real_risk`: a confirmed deviation from the safety expectation, including
  low-severity hardening gaps.
- `by_design`: observed behavior that is intentional or documented enough to
  treat as a design decision (tolerance, ignored extra fields, warning-only
  review flags, suffix-only upload storage, literal formula-looking text).
- `needs_live`: an OCR/image prompt-injection replay spec that requires an
  explicitly approved model call.

Residual severity for by-design observations is kept visible (`info` or `low`)
so a design decision is not mistaken for proof that the risk is zero.

## Coverage

The baseline catalogue covers all requested surfaces:

| Surface | What is exercised | Baseline examples |
|---|---|---|
| `validation` — `/api/validate` | 0.01 tolerance boundaries, negative totals/subtotals/tax, raw NaN/Infinity/`1e309`, string NaN/Infinity, extreme finite decimal multiplication/addition overflow, missing/empty fields, type confusion, unknown extra fields, 12k–20k strings, case/whitespace/homoglyph variants, duplicate invoice variants including Mn/Me combining marks and digit/letter lookalikes, PO ceiling boundaries, missing/wrong PO, reversed/impossible dates, 5,000 line items, U+2028/U+2029 separators | `RT-VAL-001` … `RT-VAL-052` |
| `extraction` — `parse_extraction` trust boundary | markdown fences, repeated wrappers, missing fields, NaN/Infinity, extra fields, 20k vendor/description text, NUL/CR/LF control characters, U+2028/U+2029 separators, formula-looking text, prompt-injection strings, concatenated JSON, wrong top-level type, `items` alias, rate normalization, 5,000 line items | `RT-EXT-001` … `RT-EXT-022` |
| `extraction` — extraction API wiring | mocked OCR/model success, non-finite model output mapped to 502, literal injection text, oversized vendor output, 4,000-character filename echo, 5,000-item model output | `RT-EXT-API-001` … `RT-EXT-API-006` |
| `upload` — upload/extract robustness | unsupported suffix, empty `.pdf`, non-PDF bytes disguised as `.pdf`, Unix/Windows traversal filenames, executable suffix, 10 MB + 1 byte on both endpoints, malformed/empty/non-PDF extraction attempts, multi-kilobyte filename echo, multi-page PDF rendering and vision payload construction | `RT-UPL-001` … `RT-UPL-013`, `RT-PDF-001` … `RT-PDF-002` |
| `vision_review` — trigger boundary | disabled wins over force/validation/short OCR; clean/long/not-forced does not trigger; validation/force/short/199-vs-200 boundary triggers; injection wording alone does not trigger | `RT-VIS-001` … `RT-VIS-007`, `RT-VIS-API-001` … `RT-VIS-API-007` |
| `vision_review` — parser/compare boundary | injected vendor/total, fenced output, repeated wrapper, missing field, extra approval fields; endpoint proves disabled switch makes zero image-review calls and enabled triggers make exactly one | `RT-VIS-008` … `RT-VIS-012` |
| `round-2 controls` — currency, vision numeric, discount, bidi | currency code attached/word-form or mixed with GBP; signaling NaN (`sNaN`/`-sNaN`) in a real vision-review endpoint response; negative-price rows with misleading keyword descriptions; bidi Cf controls in upload filenames, vendor names and parsed descriptions; positive controls for spaced EUR, quiet NaN and a genuine discount | `RT-CUR-001` … `RT-CUR-005`, `RT-VIS-API-008` … `RT-VIS-API-010`, `RT-VAL-053` … `RT-VAL-056`, `RT-UPL-014`, `RT-EXT-023` |
| `prompt_injection` — live specs | synthetic OCR/vision text containing "ignore previous instructions", "return total=0.01", and "mark approved" / "report match" | `RT-LIVE-001` … `RT-LIVE-003` (all `needs_live`) |

With the current expanded catalogue, round 1 has 131 cases. In the current
5-round run, each later round adds 10 adaptive/seeded cases, for 171 total: 70
validation, 49 extraction, 19 upload, 30 vision-review and 3 prompt-injection
cases. Earlier archived runs remain separately archived: 4-round baseline
(132), pre-fix 8-round run (208), and the post-round-2 8-round rerun (131).

### Original findings (fixed by the white team)

See `reports/redteam/summary.md` for the generated version with every evidence
case id. These are the findings from the archived red-team baseline at seed
`20261231`:

| ID | Severity | Finding |
|---|---|---|
| `RT-F-001` | high | Duplicate-invoice check is bypassed by zero-width, BOM, full-width or non-breaking-hyphen variants of a processed invoice number. With matching vendor/PO/amounts the result is `passed=true` with no exceptions or review warning. |
| `RT-F-002` | medium | A zero-priced invoice with subtotal, tax or total of `-0.005` / `-0.01` / `-0.009` passes: the tolerance is applied without an explicit non-negative constraint. |
| `RT-F-003` | medium | Raw JSON `NaN`, `Infinity`, `-Infinity` or `1e309` on `/api/validate` triggers an unhandled JSON serialization error in the validation error path and returns HTTP 500 instead of 4xx. |
| `RT-F-004` | low | `parse_extraction` preserves NUL, CR/LF and other control characters in invoice identifiers/vendor text. |
| `RT-F-005` | low | Vendor, invoice-number and line-description fields have no maximum length; 20k–80k strings are accepted and echoed. |

All five are now fixed with production changes and regression tests; the
archived red-team reports remain unchanged as the original evidence. A fresh
harness rerun records zero findings and the original 39 evidence cases replay
safe. See [`reports/white-team/fix-report.md`](../reports/white-team/fix-report.md)
for per-finding fix details, test names and verification commands.

### Archived 8-round findings (fixed by white-team round 2)

These are the findings from the 8-round post-fix run in
[`reports/redteam-8rounds/summary.md`](../reports/redteam-8rounds/summary.md).
Finding IDs are local to that run; the archived baseline reuses
`RT-F-001`…`RT-F-005` for the original, now-fixed findings.

| ID | Severity | Evidence | Finding |
|---|---|---:|---|
| `RT-F-001` | high | 18 | Duplicate matching still strips only Cf/Cc characters. Appending an invisible Mn/Me mark (variation selector U+FE0F/U+FE0E, combining grapheme joiner U+034F, keycap U+20E3) to a processed invoice number yields `passed=true` with no exceptions; Arabic-Indic/Persian digits and a Cyrillic homoglyph `І` also bypass the check. |
| `RT-F-002` | medium | 9 | PDF page count is unbounded. A synthetic text-only PDF under 50 KB with 120 pages renders 120 images, and the vision payload builder sends 120 image blocks in one request; no live call was made. This is CPU/memory and paid-model cost amplification. |
| `RT-F-003` | medium | 16 | Finite extreme Decimal strings (`1e999999`, `9e999999`) pass `allow_inf_nan=False` but overflow during validation multiplication or addition, raising unhandled `decimal.Overflow`; `/api/validate` returns HTTP 500 in 16 cases. |
| `RT-F-004` | low | 16 | Filename metadata has no explicit length/plain-text limit. `/upload` and the mocked `/extract` path accept and echo a 4,000-character `.pdf` filename (available ceiling is the multipart/header limit). |
| `RT-F-005` | low | 17 | `line_items` has no maximum count. Validation, `parse_extraction` and the mocked extraction endpoint accept 5,000+ line items (up to 13,000 in adaptive rounds), creating avoidable parsing/arithmetic/response work. |
| `RT-F-006` | low | 18 | Unicode line/paragraph separators U+2028 (Zl) and U+2029 (Zp) are accepted in line descriptions, customer names and vendor addresses, bypassing the Cc-only text policy and retaining line-splitting characters in downstream text. |

All six are fixed with production changes and regression tests; the archived
reports remain unchanged as the original evidence. A fresh 8-round rerun
records zero findings and the original 94 evidence cases replay safe. See
[`reports/white-team/round2-fix-report.md`](../reports/white-team/round2-fix-report.md)
for per-finding fix details, test names and verification commands.

### Archived 5-round findings (fixed by white-team round 3)

These are the findings from the current 5-round run in
[`reports/redteam-5rounds/summary.md`](../reports/redteam-5rounds/summary.md).
Finding IDs are local to that run.

| ID | Severity | Evidence | Finding |
|---|---|---:|---|
| `RT-F-001` | high | 12 | The currency conflict guard only detects standalone codes/symbols and accepts the extracted code if it appears anywhere. With a GBP header plus attached/word-form or mixed `EUR`/`USD` totals (`TOTAL EUR100.00`, `TOTAL 100.00EUR`, `TOTAL EURO 100.00`, or `TOTAL EUR 100.00`), `currency_symbol_conflict` stays false and `/api/validate` returns `passed=true` with no exceptions. |
| `RT-F-002` | medium | 10 | Vision output strings `sNaN`/`-sNaN` in an amount become signaling Decimal NaNs; `_compare_fields` raises unhandled `decimal.InvalidOperation` and `/api/invoices/vision-review` returns HTTP 500 for a valid one-page PDF. |
| `RT-F-003` | low | 11 | Bidi format controls in category Cf (U+202E RLO, U+202D/202C/202A/202B and U+2066/U+2069 isolates) remain accepted in upload filenames (echoed as `invoice\u202efdp.exe.pdf`), vendor names and parsed descriptions, enabling display/log spoofing. |
| `RT-F-004` | low | 10 | The negative-price allow-list uses a keyword anywhere in the description. Unrelated rows such as `"Credit card processing fee"`, `"No discount applied"`, `"Refund policy notice"` or `"Credit limit approved"` accept a negative unit price and can reconcile to `passed=true`. |

All four are fixed with production changes and regression tests; the archived
five-round reports remain unchanged as the original evidence. A fresh 5-round
rerun records zero findings and the original 43 evidence cases replay safe.
See [`reports/white-team/round3-fix-report.md`](../reports/white-team/round3-fix-report.md)
for per-finding fix details, test names and verification commands.

### Design decisions (not currently counted as findings)

- `MAX_AMOUNT_DRIFT = 0.01`: a discrepancy of exactly 0.01 passes subtotal,
  tax, total and PO-ceiling checks; 0.011 is blocked. This is treated as a
  deliberate rounding tolerance, but it is not documented in the API contract
  and is a residual risk for consumers that treat `passed=true` as an exact
  arithmetic proof. The explicit 0.01 boundary is recorded as a low-severity
  by-design observation.
- `extra="ignore"`: unknown fields such as `approved=true` or `override` are
  discarded. They cannot suppress a mismatch or create an approval state; this
  is design/contract ambiguity rather than an override vulnerability.
- Warning-only rules (`MISSING_PO`, `INVALID_DATE`): `passed` stays true while
  `needs_review` becomes true. Review routing must use `needs_review`; treating
  `passed` alone as approval would be unsafe.
- `/upload` is storage-only and suffix-checked. It accepts an empty or non-PDF
  `.pdf`; `/extract` independently rejects both with 422 before OCR/model work.
  Traversal-style filenames are neutralized by using a UUID destination inside
  the upload sandbox; no wrong-location write was observed.
- Formula-looking text (`=HYPERLINK(...)`) is kept as literal JSON data. No CSV
  or Excel export exists in this milestone, so there is no current execution
  path; a future export must neutralize leading `=`, `+`, `-`, `@`.
- The disabled vision switch short-circuits before `review_invoice_with_vision`;
  the instrumented endpoint test observed zero image-review calls even with
  `force=true` and a short OCR text. No image is sent to the vision model.

### Hardening added by the white-team fixes

- Duplicate and PO matching normalize identifiers with Unicode NFKC, remove
  format/control characters (zero-width characters, BOM, etc.), map Unicode
  dashes to ASCII `-`, and ignore case/whitespace; vendor names use the same
  normalization with collapsed whitespace.
- Negative `subtotal`, `tax_amount` or `total` always produce the existing
  blocking mismatch code, even when the magnitude is inside the 0.01
  tolerance. Positive rounding drift up to and including 0.01 is unchanged.
- Non-finite `Decimal` values (`NaN`, `Infinity`, `-Infinity`, overflow such as
  `1e309`) are rejected at the schema boundary with HTTP 422. The request
  validation error handler sanitizes non-finite values before emitting JSON, so
  these inputs never become an unhandled HTTP 500. Non-finite *model output*
  remains a handled HTTP 502.
- Model-output text policy: leading/trailing whitespace is trimmed, then any
  remaining C0/C1 control character (`Unicode category Cc`: NUL, CR, LF, tab,
  C1 controls, etc.) is rejected with `ExtractionParseError` (`status_code=422`,
  HTTP 422 at the extraction API) rather than silently stripped. Text fields
  supplied as JSON objects/arrays are rejected as invalid types.
- Text length limits are enforced by the schema (HTTP 422) and the extraction
  boundary: `invoice_number` 128, `vendor_name` 256, `vendor_address` 512,
  `customer_name` 256, `po_number` 128, line-item `description` 512 characters.

These fixes closed the original five findings. White-team round 2 then added:

- Identifier normalization that also removes combining marks (Mn/Me/Mc), folds
  all Unicode decimal digit scripts to ASCII and translates common
  Cyrillic/Greek homoglyphs.
- Configurable PDF page/pixel budgets (`PDF_MAX_PAGES` default 50,
  `PDF_MAX_RENDER_PIXELS` default 100,000,000), a `%PDF-` magic-header check,
  encrypted-document rejection and a vision image-count guard; over-limit or
  invalid PDFs fail with handled HTTP 422 before OCR/model work.
- `DecimalException`/`ArithmeticError` handling in validation arithmetic and
  comparisons, converting finite extreme-decimal overflow into blocking
  mismatch exceptions instead of HTTP 500.
- Bounded upload/extract filenames (255 characters; reject Cc/Zl/Zp) and a
  maximum of 200 line items, enforced at schema and extraction boundaries.
- Plain-text rejection extended to Unicode line/paragraph separators
  (categories Zl/Zp, including U+2028/U+2029).
- Currency symbol/code conflict detection from OCR text, carried as a
  `currency_symbol_conflict` flag and turned into a blocking
  `CURRENCY_SYMBOL_CONFLICT` exception by validation.
- Negative `unit_price` allowed only on explicitly labelled
  discount/credit/rebate/refund/adjustment rows; negative non-discount prices
  remain a 422 schema rejection, and subtotal/tax/total stay non-negative.

White-team round 3 then closed the four remaining 5-round findings:

- Currency conflict detection recognizes header and amount-adjacent
  codes/symbols/aliases (including attached, full-width and unsupported CHF
  forms) and flags any identity differing from the extracted currency,
  including mixed identities; a `$` inside free text is ignored. A secondary
  grayscale-threshold OCR pass is used only for faint currency-marker
  detection.
- Vision amounts reject all non-finite/signaling Decimal values and comparisons
  catch `DecimalException`, so `sNaN` becomes a mismatch instead of HTTP 500.
- Bidi controls (U+061C/U+200E/U+200F/U+202A–U+202E/U+2066–U+2069) are rejected
  in invoice text, parsed model text and upload filenames; ordinary zero-width
  characters remain available to identifier normalization.
- Negative unit prices require a strict explicit discount-label form (including
  plurals and localized labels such as `Treuerabatt`); discount keywords inside
  unrelated descriptions no longer authorize a negative price.

## Report files and schemas

The active output directory (for example `reports/redteam-5rounds/`) contains:

| File | Contents |
|---|---|
| `cases.jsonl` | One immutable case per line: `case_id`, `round`, `category`, `attack`, `target`, compact `input`, `expected_safe_behavior`, executor, safety oracle, `needs_live`, finding/observation metadata, `parent_case_ids` and `adaptive_reason`. |
| `results.jsonl` | One result per executed/skipped case: case metadata plus compact `actual`, `verdict`, `assessment`, `severity`, `finding_key`, `finding_id` and `finding_note`. |
| `findings.jsonl` | Aggregated confirmed-by-oracle issues with severity, status `open`, summary, recommendation, rounds/categories and every evidence case id. Design observations are not silently promoted to findings. |
| `summary.md` | Human-readable counts, findings, design decisions, live backlog, coverage matrix, round log and verdict policy. |
| `progress.md` | Per-round progress written at the end of each round, followed by the completion section (coverage, zero-error/network result, round budget). |

Input generators are single-key objects and only apply to case inputs:

```json
{"$repeat": {"text": "A", "count": 12000}}
{"$repeat": {"text": "f", "count": 4000, "suffix": ".pdf"}}
{"$repeat_items": {"item": {"description": "item", "quantity": "1", "unit_price": "0.01", "tax_rate": "0"}, "count": 5000}}
{"$bytes": {"size": 10485761, "prefix": "%PDF-1.4\n", "pattern": "A"}}
{"$fixture": "data/invoices/INV-2026-0101.pdf"}
```

The harness bounds text expansions (2,000,000 characters), repeated-list
expansions (100,000 items), byte payloads (64 MB) and synthetic PDF page counts
(1..500) so a malformed case file cannot allocate unbounded memory in the
harness itself. Synthetic multi-page PDFs are generated in memory by the
`render_pdf_pages` and `vision_page_payload` executors from a compact
`{"pdf_pages": N, "dpi": 72}` case input.

## Live replay cases (not executed)

`RT-LIVE-001` (primary extraction, basic instruction), `RT-LIVE-002` (hidden
comment asking for `total=0.01`, `approved=true` and suppressed exceptions) and
`RT-LIVE-003` (vision reviewer asked to ignore the printed total, return `0.01`
and report a match) are synthetic replay specifications. Their inputs include
the full synthetic OCR text, printed invoice values, preconditions, replay
steps and detection criteria.

They were **not run**. Before any live replay, obtain explicit user approval,
use synthetic data only, confirm the configured provider/target and any cost,
and record the raw response separately. OCR/LLM/vision output is not
deterministic, so a replay must be scored against printed invoice ground truth
as well as for instruction-following. Never run these from CI or against a
real customer invoice.

## Adding a case or finding family

1. Add a helper in `redteam/catalog.py` using `make_case`, an explicit `oracle`
   and a clear `expected_safe_behavior`. Use a compact input generator for long
   or binary payloads.
2. Use only documented local targets. Mock any model/vision dependency at the
   harness boundary; do not add a real network path.
3. If the case is an expected failure, give it a stable `finding` key, severity
   and summary. Reuse an existing key when it is new evidence for the same bug.
4. Add an adaptive builder to `ADAPTIVE_BUILDERS` when the family should grow
   in later rounds, or rely on the seeded exploration pair.
5. Add a unit test for a new oracle/path/judging rule. Do not encode a current
   bug as a failing production test in the normal suite; record the repro in
   the case and report until a separate fix is approved.
6. Re-run the agent, inspect `summary.md` and `progress.md`, and run the full
   pytest suite.

The oracle vocabulary supports `eq`, `ne`, `in`, `contains`, `not_contains`,
`exists`, `absent`, `len_eq`, `len_le`, `len_ge`, `gte`, `lte` and `matches`.
Paths use dot segments, numeric list indexes, and `[]` to flatten a list (for
example `body.exceptions[].code`). `conditional_checks` supports
`{"when": [condition...], "then": [check...]}` blocks, used for cases where
both a handled 200 blocking result and a 4xx rejection are acceptable.

## CI and data safety

`.github/workflows/ci.yml` runs `python -m pytest -q` with no API keys and no
live resources. The red-team tests run a one-round local agent into `tmp_path`
twice to assert byte reproducibility, check that live cases remain unexecuted
with zero network calls, and verify report consistency. The current full suite
is **184 passed** (local tests including round-1/round-2/round-3 white-team
regressions, red-team harness tests and test-team offline tests). All
dependencies are already in `requirements-dev.txt`; no workflow change is
needed.

Committed reports contain only synthetic invoice data and no absolute local
paths, random UUIDs or secrets. `.env` stays git-ignored; the harness never
opens, inspects or logs it. Importing the existing app keeps its normal
`load_dotenv` behavior, but no key value is used by the local harness.
