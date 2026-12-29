# Invoice Intake Agent

A production-minded AI agent for the messy middle of accounts payable: **extract invoice data, validate it against finance rules, route exceptions to a human, and leave an audit trail**.

This repository is the Day 1 foundation of a portfolio project for UK/EU operations and finance teams. It is intentionally synthetic-data-only at this stage.

## What works today

- FastAPI service with upload and validation endpoints
- Deterministic invoice validation:
  - vendor master check
  - line-item subtotal, tax, and total checks
  - duplicate invoice check
  - purchase-order existence, supplier, currency, and authorized-amount checks
  - invoice/due-date sanity check
- **20 synthetic invoice PDFs** across 3 layouts and 3 currencies
- **20 ground-truth JSON files** with expected fields and expected exception codes
- Supplier master, purchase orders, and processed-invoice ledger
- **15 passing tests** (validation + API)
- **20/20 invoice labels match the validation engine**

## Architecture

```mermaid
flowchart LR
    U[Browser / API client] --> F[FastAPI]
    F --> S[(Upload storage)]
    F --> X[Extraction service<br/>Day 2]
    X --> V[Validation engine]
    V --> R[Human review queue<br/>Day 3]
    R --> E[Export / ERP adapter<br/>Day 4]
    V --> A[(Audit log)]
    V --> REF[(Supplier master<br/>Purchase orders<br/>Processed invoices)]
```

Source / feedback loop:

- **Extraction** turns a PDF/image into the structured `Invoice` model.
- **Validation** is deterministic and testable. It never trusts the model for arithmetic, duplicate checks, or PO matching.
- **Review** is where low-confidence or blocked invoices go.
- **Export** produces a CSV or mock accounting-system payload.
- **Evals** run on the ground-truth set before any claim is made about quality.

## Quickstart

Requirements: Python 3.11+.

```bash
uv venv --python python3 .venv
source .venv/bin/activate
uv pip install -r requirements-dev.txt

# regenerate the synthetic dataset (Pillow is in requirements-dev.txt)
python scripts/generate_invoices.py

# run tests
pytest -q

# start the API
uvicorn app.main:app --reload
```

Open:

- http://127.0.0.1:8000/
- http://127.0.0.1:8000/docs
- http://127.0.0.1:8000/health

### API examples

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

Upload a PDF:

```bash
curl -X POST http://127.0.0.1:8000/api/invoices/upload \
  -F 'file=@data/invoices/INV-2026-0101.pdf'
```

Upload stores the file for extraction. Extraction is intentionally a Day 2 task; the response says so.

## Repository layout

```text
app/
  main.py          FastAPI routes
  models.py        Pydantic/domain models
  reference.py     loads master data and ledgers
  validation.py    deterministic finance rules
  config.py        environment-backed settings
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
  pilot_offer.md   10-day paid pilot scope and pricing
leads/
  target_accounts.csv  20 initial UK/EU agencies and invoice-AI product companies
  README.md        how to work the list and where to find more
scripts/
  generate_invoices.py deterministic synthetic dataset generator
  check_dataset.py     checks all labels against the validation engine
tests/
  test_validation.py   rule-level tests
  test_api.py          FastAPI endpoint tests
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

## Evaluation design

Current evaluation stage: **deterministic validation and API correctness**.

Current results:

| Check | Result |
|---|---:|
| Unit/API tests | 15 passed |
| Invoice labels checked against validation | 20 / 20 PASS |
| Dataset size | 20 invoices |
| Currencies | GBP, EUR, USD |
| Layouts | 3 |

Extraction accuracy is **not yet measured**; that is the Day 2 step. Do not claim extraction accuracy until it has been measured on the ground-truth fields.

See [docs/eval.md](docs/eval.md) for the planned metrics and the exact extraction labels.

## Roadmap

- **Day 2:** PDF/image extraction with structured outputs, retry/fallback, and field-level eval
- **Day 3:** human-review UI, confidence thresholds, approval flow
- **Day 4:** export/CSV adapter, audit log, deployment
- **Day 5:** hardening, tests, demo video, case study

## Security and data boundary

- Only synthetic data is committed.
- Do not commit API keys; see `.env.example`.
- Do not use real client invoices in a public demo.
- A real client engagement needs a data-processing/confidentiality agreement before handling live financial documents.

## Status

**Day 1 complete:** scaffold, validation engine, synthetic dataset, tests, positioning docs and first target list. Extraction and review UI are next.
