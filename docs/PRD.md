# Product requirements

## Problem
Small and mid-sized UAE buyers receive quotations as PDFs, scans and spreadsheets with different wording,
currencies and terms. Comparing them, checking deliveries against invoices and spotting problems is manual.

## Users
| Role (seeded, editable) | Permissions | Does |
|---|---|---|
| Procurement officer | read, procure | raises requests, uploads quotations, corrects data, asks for approval |
| Approver | read, approve | approves or rejects (never their own request) |
| Finance | read, finance | purchase orders, receipts, invoices, matching |
| Administrator | all | users, roles, organisation settings, audit log |
| Viewer | read | reads |

## MVP
Request 50 laptops; load three differently laid out quotations; extract, match equivalent products, show
specification differences and comparable totals; rank with configurable weights and explain the ranking;
show missing information; export a PDF report; inspect the original and correct errors.

## Rules the product keeps
- Money is computed with decimal arithmetic in code. There is no language model in the product.
- Uncertain product matches wait for a person.
- Missing information is shown as missing, not scored as poor.
- Low price alone does not win: an offer that misses a requirement is not eligible for recommendation.
- Nothing is approved, ordered or paid automatically.
- An alert is a signal to check, never a finding of fraud.

## Product position
From [research](research/DOMAIN_AND_COMPETITORS.md): OCR and three-way match are common in this market.
The intended differentiators are quotation normalisation and UAE-specific checks. The second is only
partly built (TRN format, VAT rate, AED base currency).

## Out of scope for this release
Payments, supplier portal, e-invoicing (PINT AE) ingestion, ERP integration, contract management.
