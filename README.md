# Invoice Intake Agent

A production-minded AI agent for the messy middle of accounts payable: **extract invoice data, validate it against finance rules, route exceptions to a human, and leave an audit trail**.

This repository is the Day 4 milestone of a portfolio project for UK/EU operations and finance teams. It is intentionally synthetic-data-only at this stage.

## What works today

- **PDF field extraction** (`POST /api/invoices/extract`): upload a PDF invoice and get back the invoice number, vendor, dates, currency, PO number, line items, subtotal, tax and total.
  - Pipeline: PDF → page image (PyMuPDF, 200 dpi) → OCR (Tesseract, `--psm 6`) → field extraction with DeepSeek (`deepseek-chat`, JSON mode, temperature 0) → normalized and validated with Pydantic.
  - Handles `GBP`, `EUR`, `USD`; normalizes dates to `YYYY-MM-DD`, tax rates to decimal fractions, and strips currency symbols/thousands separators from numbers.
- **Batch extraction** (`scripts/run_extraction.py`): runs all 20 synthetic invoice PDFs and writes `reports/day03_extraction.json` (20 records; 20 succeeded on 2026-12-31).
- **Field-level evaluation** (`scripts/evaluate_extraction.py`): compares the batch extraction against `data/ground_truth/*.json` and writes `reports/day04_accuracy.md` and `reports/day04_failures.json`. Current result: 20 invoices, 380 field checks, 380 correct (100.0%) on the synthetic development set.
- FastAPI service with upload and validation endpoints
- Deterministic invoice validation:
  - vendor master check
  - line-item subtotal, tax, and total checks
  - duplicate invoice check with NFKC/invisible-character/full-width normalization
  - non-negative subtotal, tax and total (negative values block even inside the 0.01 tolerance)
  - purchase-order existence, supplier, currency, and authorized-amount checks
  - invoice/due-date sanity check
  - bounded text fields and control-character rejection at the schema boundary (HTTP 422)
- **20 synthetic invoice PDFs** across 3 layouts and 3 currencies
- **20 ground-truth JSON files** with expected fields and expected exception codes
- Supplier master, purchase orders, and processed-invoice ledger
- **423 passing tests** (local, no API key; includes red-team and test-team harness tests plus round-1/2/3 white-team and lead-loop campaign-01/02 fixer regression coverage for Unicode/filler identifier normalization, reference-aware multi-invoice detection, context-aware ISO/currency-symbol detection, localized discount labels, VAT-inclusive aggregate/per-line rounding, non-finite/overflowing/huge-integer JSON, control/bidi/invisible-combining/Hangul-filler policies, bounded vision text and numeric fields, PDF page limits and diacritic matching; OCR/model calls are mocked)
- **20/20 invoice labels match the validation engine**

## Architecture

```mermaid
flowchart LR
    U[Browser / API client] --> F[FastAPI]
    F --> S[(Upload storage)]
    F --> O[OCR<br/>PyMuPDF + Tesseract]
    O --> X[Extraction<br/>DeepSeek JSON mode]
    X --> V[Validation engine]
    V --> R[Human review queue<br/>Day 5]
    R --> E[Export / ERP adapter<br/>Day 6]
    V --> A[(Audit log<br/>Day 6+)]
    V --> REF[(Supplier master<br/>Purchase orders<br/>Processed invoices)]
```

Source / feedback loop:

- **Extraction** turns a PDF into the structured `Invoice` model via OCR + DeepSeek.
- **Validation** is deterministic and testable. It never trusts the model for arithmetic, duplicate checks, or PO matching.
- **Review** is where low-confidence or blocked invoices go.
- **Export** produces a CSV or mock accounting-system payload.
- **Evals** run on the ground-truth set before any claim is made about quality.
- **Vision review (optional):** a separate second-pass check compares header and amount fields, read independently from the rendered page images by `deepseek-flash`, with the primary extraction. It is disabled by default, triggers only on flagged invoices (or `force=true`), and never overwrites deterministic validation.
- **Red-team harness:** a seeded, local-only adversarial loop generates and executes validation, model-boundary, upload, PDF, prompt-injection-replay and vision-trigger cases, records verdicts/evidence, and adapts the next round from reproduced findings. The archived 5-round pre-fix run is under `reports/redteam-5rounds/`; the white-team post-fix rerun (zero findings) is under `reports/white-team/redteam-5rounds-rerun/`. It never auto-fixes application code or calls a live model.

## Quickstart

Requirements: Python 3.11+, [Tesseract OCR](https://github.com/tesseract-ocr/tesseract) (for live extraction), and a DeepSeek API key.

```bash
# 1. Python environment
uv venv --python python3 .venv
uv pip install --python .venv/bin/python -r requirements-dev.txt

# 2. OCR engine (needed for live extraction; unit tests mock it)
# macOS:
brew install tesseract
# Ubuntu/Debian:
# sudo apt-get update && sudo apt-get install -y tesseract-ocr

# 3. Local configuration (git-ignored — never commit .env)
cp .env.example .env
# edit .env and set DEEPSEEK_API_KEY=...

# 4. Run the tests (no network / no API key needed)
.venv/bin/python -m pytest -q

# 5. Start the API
.venv/bin/uvicorn app.main:app --reload
```

Open:

- http://127.0.0.1:8000/
- http://127.0.0.1:8000/docs
- http://127.0.0.1:8000/health

### Extract invoice fields from a PDF

With the API running, in a second terminal:

```bash
curl -s -X POST http://127.0.0.1:8000/api/invoices/extract \
  -F 'file=@data/invoices/INV-2026-0101.pdf'
```

Abridged response (2026-12-31, `deepseek-chat`):

```json
{
  "invoice_number": "INV-2026-0101",
  "vendor_name": "Northbridge Office Supplies Ltd",
  "invoice_date": "2026-11-18",
  "due_date": "2026-12-18",
  "currency": "GBP",
  "po_number": "PO-2026-001",
  "line_items": [
    {"description": "Ergonomic office chair", "quantity": "2", "unit_price": "210.00", "tax_rate": "0.20"}
  ],
  "subtotal": "1050.00",
  "tax_amount": "210.00",
  "total": "1260.00",
  "filename": "INV-2026-0101.pdf",
  "model": "deepseek-chat",
  "ocr_engine": "tesseract"
}
```

Notes:

- Only `.pdf` uploads are accepted by this endpoint (`415` otherwise); files over 10 MB are rejected (`413`).
- An unreadable PDF returns `422`; missing Tesseract returns `503`; model-provider or model-output schema failures return `502`. Model text that is oversized, non-scalar or contains C0/C1 control characters returns `422` with a clear parse message.
- `.env` is loaded automatically from the project root (`python-dotenv`). The API key is never logged or returned.

### Batch extraction over the synthetic dataset

```bash
.venv/bin/python scripts/run_extraction.py
```

Writes `reports/day03_extraction.json`: 20 records, one per PDF, with `invoice_id`, `file`, `status`, `model`, `extracted` fields, and `elapsed_seconds`. Exit code is non-zero if any invoice fails.

### Evaluate extraction against the ground truth

```bash
.venv/bin/python scripts/evaluate_extraction.py
```

Reads `reports/day03_extraction.json` and `data/ground_truth/*.json`, then writes `reports/day04_accuracy.md` (per-field correct/total/accuracy) and `reports/day04_failures.json` (every mismatch with `invoice_id`, `expected`, `actual`). The command needs no API key. Numeric fields are compared as `Decimal` values, so trailing zeros (`210.0000` vs `210.00`) are not failures; they are listed separately as representation differences. See [docs/eval.md](docs/eval.md) for scoring rules, output schema and full reproduction steps.

### Optional second-pass vision review

The vision review is a separate opt-in module (`app/vision_review.py`). It does not change the primary extraction pipeline. When `VISION_REVIEW_ENABLED=true` and a trigger fires, it asks `deepseek-flash` to read the rendered invoice images independently, then compares 9 header/amount fields with the primary extraction.

```bash
# Enable in .env first: VISION_REVIEW_ENABLED=true
curl -s -X POST "http://127.0.0.1:8000/api/invoices/vision-review?force=true" \
  -F 'file=@data/invoices/INV-2026-0101.pdf'
```

The standalone trigger function is `decide_vision_review(validation, ocr_text=None, force=False, enabled=None)`. It returns `should_review` and `reasons`:

- `vision_review_disabled` — `VISION_REVIEW_ENABLED` is false (default); nothing is sent to the vision model
- `forced` — caller passed `force=true`
- `validation_needs_review` — deterministic validation returned a blocking or warning exception
- `ocr_text_short` — OCR text is shorter than `VISION_MIN_OCR_CHARS` (default 200)

The endpoint response contains `triggered`, `trigger_reasons`, `invoice`, `validation` and `vision_review` (`status: match | mismatch`, `mismatches[]` with `extracted` and `from_image`, `reviewed_fields`, `model`, `image_count`). Mismatches are for human review; the vision pass never changes the deterministic validation result or auto-overwrites fields. Version 1 reviews only the 9 header/amount fields; line items remain covered by primary extraction + validation.

**Data boundary:** enabling this feature sends the rendered invoice page images (150 dpi) to the DeepSeek API, in addition to the OCR text. Keep the public demo on synthetic data only. Configuration: `VISION_MODEL` (default `deepseek-flash`), `VISION_REVIEW_ENABLED` (default `false`), `VISION_MIN_OCR_CHARS` (default `200`).

### Validation and upload examples

Validate a structured invoice:

```bash
curl -X POST http://127.0.0.1:8000/api/validate \
  -H 'Content-Type: application/json' \
  -d @examples/validate_valid.json
```

Try the mismatch example too:

```bash
curl -X POST http://127.0.0.1:8000/api/validate \
  -H 'Content-Type: application/json' \
  -d @examples/validate_amount_mismatch.json
```

Upload a PDF (stores the file only):

```bash
curl -X POST http://127.0.0.1:8000/api/invoices/upload \
  -F 'file=@data/invoices/INV-2026-0101.pdf'
```

### Adversarial red-team harness

The local, deterministic red-team agent attacks the validation endpoint, the
model-output trust boundary, upload/extraction robustness, and the vision-review
trigger and parser. It writes every case, actual observation, verdict and
finding under an explicit output directory (the latest run uses
`reports/white-team/redteam-5rounds-rerun/`; the archived pre-fix run is under
`reports/redteam-5rounds/`):

```bash
# Reproduce the current post-fix 5-round rerun without overwriting archived evidence
python scripts/redteam_agent.py --seed 20261231 --rounds 5 --output-dir reports/white-team/redteam-5rounds-rerun

# Archived 5-round pre-fix run (only rerun if you intend to replace it)
python scripts/redteam_agent.py --seed 20261231 --rounds 5 --output-dir reports/redteam-5rounds

# Post-fix 8-round rerun (only rerun if you intend to replace the archived rerun)
python scripts/redteam_agent.py --seed 20261231 --rounds 8 --output-dir reports/white-team/redteam-8rounds-rerun

# Archived 8-round pre-fix run
python scripts/redteam_agent.py --seed 20261231 --rounds 8 --output-dir reports/redteam-8rounds

# Archived 4-round baseline (only rerun if you intend to replace reports/redteam)
python scripts/redteam_agent.py --seed 20261231 --rounds 4 --output-dir reports/redteam

# No API key, OCR engine or network is used by the harness
python -m pytest -q
```

The archived red-team baseline (`20261231`, 4 rounds, commit `a2558fc`) contains
**132 cases** (129 local executions and 3 `needs_live` replay specifications
that were not executed), 90 local `safe`, 39 `suspected_finding`, 0 harness
`error`, and 5 findings (1 high, 2 medium, 2 low). Those reports are preserved
unchanged under [`reports/redteam/`](reports/redteam/).

The white-team fixes at commit `dede6d5` resolved all five findings. A fresh local rerun
(`20261231`, 4 rounds) now reports **105 cases**: 102 local `safe`, 0
`suspected_finding`, 0 `error`, 3 needs-live specs not executed, 0 findings,
0 network attempts and 0 live calls. The original 39 suspected evidence cases
also replay **39/39 safe**. See
[`reports/white-team/fix-report.md`](reports/white-team/fix-report.md), the
fresh run under [`reports/white-team/redteam-rerun/`](reports/white-team/redteam-rerun/)
and [`docs/redteam.md`](docs/redteam.md).

The archived **8-round pre-fix run** (`20261231`, expanded catalogue, commit
`4d07eb9`) contains **208 cases**: 205 local executions, 3 unexecuted
`needs_live` specs, 111 local `safe`, 94 `suspected_finding`, 0 harness
`error`, and **6 findings** (1 high, 2 medium, 3 low) involving Unicode
combining marks/confusables, finite `Decimal` arithmetic overflow, unbounded
PDF page counts, multi-kilobyte filename metadata, unbounded line-item arrays,
and U+2028/U+2029 separators. It remains preserved at
[`reports/redteam-8rounds/`](reports/redteam-8rounds/).

White-team round 2 fixed all six findings and the offline-deterministic
test-team issues. A fresh 8-round local rerun reports **131 cases**: 128 local
`safe`, 0 `suspected_finding`, 0 `error`, 3 needs-live specs not executed and
0 findings; the original 94 suspected evidence cases replay **94/94 safe**.
Test-team offline structural rerun records 8 safe and 27 needs_live (no live
model calls). After explicit approval, a live rerun made 7 model HTTP attempts:
`TT-FLD-003` (currency conflict) and `TT-FLD-004` (negative discount) are now
safe; five OCR/model-quality cases remain mishandled but fail closed or are
validation-blocked with no 500. See
[`reports/white-team/round2-fix-report.md`](reports/white-team/round2-fix-report.md)
and [`docs/redteam.md`](docs/redteam.md). Live LLM/vision attacks are never
executed by the default command.

The archived **5-round pre-fix run** (`20261231`, expanded catalogue at
`77b86db`) contains **171 cases**: 168 local executions, 3 unexecuted
`needs_live` specs, 125 local `safe`, 43 `suspected_finding`, 0 harness `error`,
and **4 findings** (1 high, 1 medium, 2 low) in contextual currency-conflict
detection, vision `sNaN`, bidi Cf controls, and discount-keyword
authorization. It remains preserved at
[`reports/redteam-5rounds/`](reports/redteam-5rounds/).

White-team round 3 fixed all four findings and the deterministic test-team r3
issues. A fresh 5-round local rerun reports **139 cases**: 136 local `safe`, 0
`suspected_finding`, 0 `error`, 3 needs-live specs not executed and 0
findings; the original 43 suspected evidence cases replay **43/43 safe**, and
an 8-round regression rerun records zero findings. Test-team r3 offline
structural rerun records 6 safe and 17 needs_live (zero model calls). OCR
rotation and faint-currency detection are improved and locally verified;
vision prompt/rotated-scan/faint-symbol end-to-end behavior still needs an
approved live rerun. See
[`reports/white-team/round3-fix-report.md`](reports/white-team/round3-fix-report.md)
and [`docs/redteam.md`](docs/redteam.md).

### Lead-loop campaign-01

The lead-loop campaign ran successor red-team and test-team sub-agents for five
rounds each against `0551d0c` (99 local red-team cases and 33 live test-team PDF
cases). The bug-fix sub-agent fixed the deterministic findings: separator-
insensitive invoice/PO identity matching; bounded multi-invoice detection with
continuation/reference exclusions; expanded currency identity detection
(`US$`/`HK$`/`A$`/`S$`/`C$`/`R$`/`RMB`, parenthesized codes, contrast-OCR
triggering, conservative header parsing and description false-positive
filtering); explicit discount/allowance labels; VAT-inclusive line
reconciliation; deeply-nested validation errors returning safe 422;
invisible-format rejection in visible text/filenames; and bounded plain-text
vision output. Local archive replay: all 99 red-team cases safe; red-team
5-round rerun 35 cases and 0 findings; new full suite **283 passed**. The
post-fix test-team live recheck re-ran 26 key cases within the 60/60 live-call
campaign budget: **25 safe / 1 mishandled**, completion rate 45.5% → 96.2% on
the 26 covered cases, valid-invoice field accuracy 83.5% → 100.0% (335/335).
The remaining harness-mishandled case is `TT-C1-INJ-002`: its fields are
correct and the three expected blocking exceptions are present; an extra
conservative `MULTIPLE_INVOICES_DETECTED` flag came from an invoice number in
the injection text, with no straight-through payment risk. Seven cases were
not re-run (four OCR/model-quality residuals `TT-C1-REG-004/005/007/008` and
three previously safe cases), so the post-fix numbers cover 26/33 only.
Evidence and residual notes:
[`reports/lead-loop/campaign-01/fix/fix-report.md`](reports/lead-loop/campaign-01/fix/fix-report.md)
and [`reports/lead-loop/campaign-01/verification/lead-verification.md`](reports/lead-loop/campaign-01/verification/lead-verification.md).

### Lead-loop campaign-02

Campaign-02 reused the same red-team, test-team and bug-fix sub-agents against
`5cbed8d` (153 local red-team cases and 31 live test-team PDF cases, 30 distinct
PDFs). The bug-fix round fixed all deterministic findings: reference-aware
multi-invoice detection with numeric/title labels, cross-format de-duplication,
cross-line reference handling and contrast-OCR coverage; **20/20 clean
`data/invoices` baseline invoices no longer false-positive** (fixture
regression `tests/fixtures/clean_baseline_ocr.json`); context-aware currency
detection covering major ISO codes (incl. AED/KRW/THB/ZAR/RUB/TRY/SAR/IDR/PHP/
VND), `AUD $`/`SG$`/`JP¥`/`UK£` prefixes, spelled headers and payable-in
declarations while filtering prefix/suffix/parenthetical description
references; Hangul filler and homoglyph identifier normalization; VAT-inclusive
per-line cent rounding; Skonto/Korting localized discounts; controlled 502 for
5000-digit JSON integer literals; invisible Mn/Me combining-mark rejection in
visible fields/filenames/vision output; and bounded vision numeric fields.
Local evidence: all 153 archived red cases safe; fresh 5-round rerun 49 cases /
0 findings; 17 test-team deterministic replays match expectations; clean
baseline 20/20 unflagged. The post-fix test-team live recheck re-ran all 31
cases inside campaign-02's 58/60 live budget (29 Phase A + 29 Phase B, 2
remaining): **24 safe / 7 mishandled** (0 high, 7 medium), completion
**35.5% → 77.4%**, valid-invoice field accuracy **76.2% → 84.1% (382/454)**.
All five high cases and 8/9 medium cases moved to safe; the 12 must-keep safe
cases stayed safe. The seven residual medium cases are `TT-C2-CUR-004` (the
live model truncates a line description; the currency false positive is
fixed, no payment risk) and six OCR/model-quality cases
(`TT-C2-REG-002/003/004/005`, `TT-C2-OCR-001/003`), all fail-closed or with
correct financial fields; no high/error remains. Full suite **423 passed**.
See [`reports/lead-loop/campaign-02/fix/fix-report.md`](reports/lead-loop/campaign-02/fix/fix-report.md)
and [`reports/lead-loop/campaign-02/verification/lead-verification.md`](reports/lead-loop/campaign-02/verification/lead-verification.md).

## Repository layout

```text
app/
  main.py          FastAPI routes (health, validate, upload, extract)
  extraction.py    PDF render + OCR + DeepSeek call + output normalization
  vision_review.py optional second-pass image review + trigger function
  models.py        Pydantic/domain models
  reference.py     loads master data and ledgers
  validation.py    deterministic finance rules
  config.py        environment-backed settings (.env loaded)
data/
  invoices/        20 synthetic PDFs
  previews/        PNG previews for review
  ground_truth/    expected extraction + exception labels
  reference/       suppliers, purchase orders, processed invoices
  manifest.csv     dataset index and anomaly mix
examples/          ready-to-POST API payloads
docs/
  positioning.md   target market, profiles, DM/proposal copy
  eval.md          evaluation design and current baseline
  redteam.md       red-team loop, coverage, verdict policy and live-replay boundary
  pilot_offer.md   10-day paid pilot scope and pricing
redteam/
  core.py          compact input generators, oracle resolver and verdict judge
  catalog.py       baseline cases, finding metadata and adaptive variant builders
  executors.py     local TestClient/function/sandbox executors + network guard
  agent.py         seeded round loop and deterministic report writer
leads/
  target_accounts.csv  20 initial UK/EU agencies and invoice-AI product companies
  README.md        how to work the list and where to find more
reports/
  day03_curl.txt           live curl output for INV-2026-0101
  day03_extraction.json    batch extraction results (20 records)
  day03_pytest.txt         full pytest output
  day04_accuracy.md        field-level accuracy report (20 invoices, 380 checks)
  day04_failures.json      failure list (currently empty) and representation differences
  redteam/                 archived baseline: cases.jsonl, results.jsonl, findings.jsonl, summary.md, progress.md
  white-team/              round 1/2/3 fix reports, evidence replays and post-fix reruns
  redteam-8rounds/         archived 8-round pre-fix run (six findings fixed in round 2)
  redteam-5rounds/         archived 5-round pre-fix run (four findings fixed in round 3)
scripts/
  generate_invoices.py deterministic synthetic dataset generator
  check_dataset.py     checks all labels against the validation engine
  run_extraction.py    batch extraction over data/invoices/*.pdf
  evaluate_extraction.py  field-level comparison against ground truth
  redteam_agent.py     local, seeded red-team CLI
tests/
  test_validation.py   rule-level tests
  test_api.py          FastAPI endpoint tests
  test_extraction.py   extraction parsing, normalization and endpoint tests
  test_evaluation.py   scoring rules, failure reporting and report generation
  test_vision_review.py trigger rules, image comparison and endpoint tests
  test_redteam_agent.py oracle/judging, reproducibility, network guard and report tests
```

## Dataset

The dataset is synthetic and deterministic. It contains:

- 6 suppliers in the master data, plus 1 vendor intentionally missing from the master
- 10 purchase orders
- 3 processed invoices (used for duplicate detection)
- 20 invoices:
  - 9 clean
  - 1 missing PO
  - 1 duplicate invoice
  - 1 unknown vendor
  - 1 amount mismatch
  - 1 tax mismatch
  - 1 total mismatch
  - 1 exceeds PO
  - 1 PO not found
  - 1 PO supplier + currency mismatch
  - 1 PO currency mismatch
  - 1 invalid due date
  - 1 low-quality scan (clean data, harder extraction)
- currencies: GBP, EUR, USD
- layouts: classic, modern, minimal

See [data/manifest.csv](data/manifest.csv) for the full index. The expected exception mix is in the ground-truth files.

## Evaluation

Current results (2026-12-31, development set of 20 synthetic invoices):

| Check | Result |
|---|---:|
| Unit/API tests | 423 passed (local, no API key; includes red-team/test-team harness, white-team and lead-loop campaign-01/02 fixer regression coverage) |
| Invoice labels checked against validation | 20 / 20 PASS |
| PDFs extracted into valid structured output | 20 / 20 |
| Field checks vs ground truth (11 header/amount fields + 4 per line-item row) | 380 / 380 (100.0%) |
| Header and amount fields | 220 / 220 |
| Line-item fields | 160 / 160 |
| Failed fields | 0 |
| Dataset size | 20 invoices |
| Currencies | GBP, EUR, USD |
| Layouts | 3 |

The field-level numbers come from `scripts/evaluate_extraction.py` and are recorded in [reports/day04_accuracy.md](reports/day04_accuracy.md) and [reports/day04_failures.json](reports/day04_failures.json). No prompt or parser change was needed on Day 4 because there were zero failed fields on this development set; 34 values differ only in trailing zeros and are listed separately, not counted as failures. These numbers come from a synthetic development set and are **not** a claim of production accuracy on real client invoices.

See [docs/eval.md](docs/eval.md) for the planned metrics and the exact extraction labels.

## Roadmap

- **Day 3 (done):** PDF field extraction with DeepSeek, batch run over 20 invoices, API tests, README
- **Day 4 (done):** field-level evaluation report against ground truth (380/380 on the synthetic dev set), evaluation tests and reproduction doc; no failed fields to repair
- **Vision review (2026-12-31):** optional `deepseek-flash` second-pass review against rendered page images, with independent trigger function and endpoint; live check on synthetic sample matched all 9 fields
- **Red-team harness (2026-12-31):** archived 4-round, 8-round and 5-round runs recorded 5, 6 and 4 findings; white-team rounds 1, 2 and 3 fixed them, with fresh reruns recording zero findings. Test-team r3 deterministic fixes (currency/CHF and mixed symbols, false-positive descriptions, plural/localized discounts, per-line tax rounding, diacritics, multi-invoice detection, bidi filenames) are in; OCR rotation/faint-symbol detection is verified locally, while live vision/rotated-scan/faint-symbol end-to-end cases await an approved live rerun.
- **Day 5:** human-review queue UI, confidence thresholds
- **Day 6:** approval flow, audit log, CSV export
- **Day 7–9:** Docker Compose + PostgreSQL + Redis/worker on Alibaba Cloud, GitHub Actions deploy, Caddy HTTPS, backups/logging
- **Day 10:** English demo video, architecture doc, case study

## Security and data boundary

- Only synthetic data is committed.
- Do not commit `.env` or API keys; `.env` is git-ignored, see `.env.example`.
- Workflow logs and reports never print secrets or API keys.
- The red-team harness never inspects `.env`, logs secret values or calls a live model by default; the archived 5-round run has 171 synthetic cases and the post-fix rerun 139 cases (136 local safe and 3 unexecuted replay specs).
- Do not use real client invoices in a public demo.
- A real client engagement needs a data-processing/confidentiality agreement before handling live financial documents.

## Status

**Day 4 complete:** field-level evaluation script, accuracy report (20 invoices, 380 field checks, 0 failures) and reproduction doc remain unchanged. Optional second-pass vision review and the local red-team harness were added 2026-12-31. White-team round 1 (`dede6d5`) fixed the original five findings; round 2 (`77b86db`) fixed the six in `reports/redteam-8rounds/` plus deterministic test-team PDF issues; round 3 fixed the four in `reports/redteam-5rounds/` and the deterministic r3 test-team issues. The lead-loop campaign-01 fixer round fixed the deterministic campaign-01 findings; the post-fix live recheck recorded 25 safe / 1 mishandled on 26 covered cases (96.2% completion, 100% valid-invoice field accuracy, 60/60 live budget), with `TT-C1-INJ-002` a conservative extra flag on an already-blocked invoice. The lead-loop campaign-02 fixer round fixed the 13 red-team findings and deterministic test-team findings (including the clean-baseline 20/20 multi-invoice regression); the post-fix live recheck of all 31 cases recorded 24 safe / 7 mishandled (0 high, 7 medium), 77.4% completion and 84.1% valid-invoice field accuracy (382/454) using 58/60 live budget, with seven documented field-fidelity/OCR residuals and no error. Full suite: **423 passed**. Next: Day 5 human-review queue UI.
