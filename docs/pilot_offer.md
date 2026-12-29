# Invoice Intake Agent — 10-day paid pilot

## One-line offer

**Turn 20–30 sample invoices into a reviewed workflow**: extract invoice fields, validate finance rules, route exceptions to a human, and export clean rows.

## Who it is for

- UK/EU accounting, bookkeeping, or finance-operations teams
- AI automation agencies that need white-label backend/agent delivery
- Finance-automation product teams that need overflow engineering

## Scope

### In scope

- 20–30 sample invoices supplied by the client (synthetic or redacted)
- Extraction of agreed fields:
  - vendor name
  - invoice number
  - invoice date
  - due date
  - currency
  - PO number
  - line items (description, quantity, unit price, tax rate)
  - subtotal, tax, total
- Deterministic validation:
  - arithmetic checks (subtotal, tax, total)
  - duplicate invoice detection
  - supplier master check
  - PO existence, supplier, currency, authorized amount
  - due-date sanity check
- Human-review screen for exceptions and low-confidence results
- CSV export in an agreed schema
- Evaluation report on the sample set
- Handover document and source code

### Out of scope (unless separately priced)

- Live ERP/Xero/QuickBooks integration
- Production SSO, multi-tenant architecture, custom RBAC
- Payments, bank changes, or financial advice
- Mobile app
- 24/7 support or uptime SLA
- Handling real client data before a DPA/confidentiality agreement
- Model training/fine-tuning (extraction prompt + API models only)

## Timeline

| Day | Deliverable |
|---|---|
| 0 | Paid kickoff; sample documents and acceptance fields agreed |
| 1–2 | Invoice schema, extraction baseline, initial field-level evaluation |
| 3–4 | Validation rules and exception codes; sample-set review |
| 5–6 | Human-review screen and approval flow |
| 7 | CSV export, evaluation report, bug fixes |
| 8–9 | Client review, one revision round, handover |
| 10 | Buffer / acceptance |

## Deliverables

1. Working demo (hosted or runnable locally)
2. Source code
3. Evaluation report with field-level accuracy and exception detection
4. Handover document (setup, architecture, known limits)
5. 30-minute walkthrough call
6. One revision round within the agreed scope

## Suggested success criteria

These are **suggested** targets; final thresholds must be agreed after the sample set is reviewed. Do not promise accuracy blindly.

- Mean extraction accuracy on agreed header fields: **≥95%** on the agreed test set
- All arithmetic, duplicate, and PO-related blocking exceptions routed to review
- 100% of low-confidence/flagged invoices require human approval before export
- Reviewer can approve or reject an invoice without using the command line
- Evaluation report is reproducible with one command

Document quality affects accuracy. A client with rotated, handwritten, or low-resolution scans may need a larger scope.

## Commercials

| Item | Price |
|---|---:|
| Standard pilot fee | **$1,200** |
| Founding-client pilot (first two clients, in exchange for a testimonial and an anonymized case study) | **$900** |
| Model/API usage | At cost, prepaid or billed separately |
| Additional workflows / ERP integration | Quoted separately |
| Ongoing maintenance | From **$300/month** for 4–8 hours |

**Payment terms:** 50% upfront and 50% on acceptance for direct clients; platform escrow/milestones for marketplace clients. For a first pilot, prefer a marketplace escrow or milestone payment.

## Client responsibilities

- Provide 20–30 redacted or synthetic invoices
- Confirm the exact fields and validation rules
- Nominate one reviewer for acceptance
- Provide a sample output format (CSV columns)
- Respond to clarification requests within one business day

## Data and confidentiality

- Default: synthetic or redacted data only in the public demo.
- For real data: sign a confidentiality/data-processing agreement first; agree on storage location, retention, subprocessors (LLM provider), and deletion.
- Do not upload client documents to free/consumer AI tools.
- The portfolio case study will be anonymized and approved in writing before publication.

## IP

- On full payment, the client owns the project-specific deliverables.
- The contractor retains ownership of pre-existing generic components, libraries, and know-how, and grants the client a perpetual license to use them as part of the deliverables.
- Open-source dependencies remain under their own licenses.

## Next step

**20-minute scoping call** with:

1. One example invoice (redacted) or a description of the current process
2. The 5–10 fields that matter most
3. Current tooling (ERP, accounting system, email intake)
4. What “done” means for the first 30 days

Send the one-page demo and ask for a small paid pilot, not a large fixed-price build.
