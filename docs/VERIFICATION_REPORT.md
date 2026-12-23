# Implementation and verification report — 2026-12-23

## Implemented
Extraction pipeline, quotation comparison with weighted scoring, approvals, purchase orders, receipts,
invoices, three-way match, risk checks, supplier profiles, dashboard, question assistant, PDF report,
web app, Docker packaging. Detail: [REQUIREMENTS_TRACEABILITY.md](REQUIREMENTS_TRACEABILITY.md).

## Actual results (final code)
| Check | Result |
|---|---|
| Backend tests | 44 passed |
| `ruff check` | clean |
| `alembic check` (after initial migration) and upgrade to the second | passed |
| Frontend type check and build | passed; bundle above 500 kB warning |
| Frontend tests | 4 passed |
| `docker compose` build and run | health ok, web 200, scanned quotation processed, no errors in API log |
| Extraction, synthetic | 1.00 on familiar wording; **holdout recall 0.50** |
| Anomaly, synthetic | precision 0.977, recall 0.988 at the shipped threshold |

## Checked by hand in the browser
Sign in, dashboard, comparison of the three demo quotations, recording an exchange rate, source highlight,
sending for approval, uploading order/delivery/invoice, three-way match (50/45/50, AED 17,250 exposure),
risk list, one assistant question, narrow mobile width. Most of this was before the review fixes; after them
only the dashboard, the invoice screen and re-running the match were rechecked.

## Not checked in the browser
Saving corrections, approving or rejecting, creating an order from an approval, recording a delivery,
clearing or holding an invoice (the confirm dialog cannot be answered in the test browser), settings and user
screens, supplier price chart, downloading the report from the reports page.

## Not done, limitations, debt
See the traceability matrix, [SECURITY.md](SECURITY.md) and [MODEL_EVALUATION.md](MODEL_EVALUATION.md).
In short: no embeddings or LLM, no real-document evaluation, no Arabic OCR, no per-line VAT or e-invoicing,
no retention controls, no browser end-to-end tests, CI never run, local file storage, extraction and rate
limiting inside the API process, row locks untested under concurrency.

The requested specialist research and independent review were run as agents; the build was done by the
primary session.

## How to run
[README](../README.md).
