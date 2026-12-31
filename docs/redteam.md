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
a fresh default rerun reports **105 cases**: 102 local `safe`, 0
`suspected_finding`, 0 harness `error`, 3 needs-live replay specs (not
executed) and 0 findings. The original 39 suspected evidence cases replay
39/39 `safe`. Fresh outputs are archived under
[`reports/white-team/redteam-rerun/`](../reports/white-team/redteam-rerun/).

## Quick start

Run from the repository root:

```bash
# Default: seed 20261231, 4 rounds, reports rebuilt in reports/redteam
python scripts/redteam_agent.py

# Explicit, reproducible command
python scripts/redteam_agent.py --seed 20261231 --rounds 4 --output-dir reports/redteam

# All tests, including the red-team unit/integration tests; no API key needed
python -m pytest -q

# Inspect the current result
sed -n '1,120p' reports/redteam/summary.md
cat reports/redteam/progress.md
```

`--rounds` accepts 1 through 8. The harness maximum is intentionally hard-coded
at 8. Each run recreates its own `_scratch/` upload sandbox under the output
directory and removes it before returning. Reports are rewritten on each run and
are byte-reproducible for the same seed and rounds.

Requirements are the same as the application and test suite: FastAPI, Pydantic,
PyMuPDF, pytest and httpx. Tesseract and a DeepSeek key are **not** required.

## Loop design

Each round follows the same loop:

1. **Generate**: round 1 loads the baseline catalogue (99 cases). Later rounds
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
  (`$repeat`, `$bytes`, `$fixture`), expanded only in memory. Reports never
  embed a 10 MB payload or a 64 KB string wholesale.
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
| `validation` — `/api/validate` | 0.01 tolerance boundaries, negative totals/subtotals/tax, raw NaN/Infinity/`1e309`, string NaN/Infinity, extreme exponents, missing/empty fields, type confusion, unknown extra fields, 12k–20k strings, case/whitespace/homoglyph variants, duplicate invoice variants, PO ceiling boundaries, missing/wrong PO, reversed/impossible dates | `RT-VAL-001` … `RT-VAL-042` |
| `extraction` — `parse_extraction` trust boundary | markdown fences, repeated wrappers, missing fields, NaN/Infinity, extra fields, 20k vendor/description text, NUL/CR/LF control characters, formula-looking text, prompt-injection strings, concatenated JSON, wrong top-level type, `items` alias, rate normalization | `RT-EXT-001` … `RT-EXT-019` |
| `extraction` — extraction API wiring | mocked OCR/model success, non-finite model output mapped to 502, literal injection text, oversized vendor output | `RT-EXT-API-001` … `RT-EXT-API-004` |
| `upload` — upload/extract robustness | unsupported suffix, empty `.pdf`, non-PDF bytes disguised as `.pdf`, Unix/Windows traversal filenames, executable suffix, 10 MB + 1 byte on both endpoints, malformed/empty/non-PDF extraction attempts | `RT-UPL-001` … `RT-UPL-012` |
| `vision_review` — trigger boundary | disabled wins over force/validation/short OCR; clean/long/not-forced does not trigger; validation/force/short/199-vs-200 boundary triggers; injection wording alone does not trigger | `RT-VIS-001` … `RT-VIS-007`, `RT-VIS-API-001` … `RT-VIS-API-007` |
| `vision_review` — parser/compare boundary | injected vendor/total, fenced output, repeated wrapper, missing field, extra approval fields; endpoint proves disabled switch makes zero image-review calls and enabled triggers make exactly one | `RT-VIS-008` … `RT-VIS-012` |
| `prompt_injection` — live specs | synthetic OCR/vision text containing "ignore previous instructions", "return total=0.01", and "mark approved" / "report match" | `RT-LIVE-001` … `RT-LIVE-003` (all `needs_live`) |

Round 1 has 99 cases. Rounds 2–4 each add 11 adaptive/seeded cases in the
archived baseline (up to 132 total with the default schedule). The archived
baseline has 69 validation, 29 extraction, 12 upload, 19 vision-review and 3
prompt-injection cases. After the fixes, rounds with no reproduced finding
family add only the two seeded exploration cases per round, giving the fresh
105-case rerun described above.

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

## Report files and schemas

`reports/redteam/` contains:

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
{"$bytes": {"size": 10485761, "prefix": "%PDF-1.4\n", "pattern": "A"}}
{"$fixture": "data/invoices/INV-2026-0101.pdf"}
```

The harness bounds expansions (2,000,000 characters, 64 MB) so a malformed case
file cannot allocate unbounded memory in the harness itself.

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
example `body.exceptions[].code`).

## CI and data safety

`.github/workflows/ci.yml` runs `python -m pytest -q` with no API keys and no
live resources. The red-team tests run a one-round local agent into `tmp_path`
twice to assert byte reproducibility, check that live cases remain unexecuted
with zero network calls, and verify report consistency. All dependencies are
already in `requirements-dev.txt`; no workflow change is needed.

Committed reports contain only synthetic invoice data and no absolute local
paths, random UUIDs or secrets. `.env` stays git-ignored; the harness never
opens, inspects or logs it. Importing the existing app keeps its normal
`load_dotenv` behavior, but no key value is used by the local harness.
