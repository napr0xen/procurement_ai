# Roadmap

Delivered: research, schema and tenancy, document extraction, quotation comparison, approvals, orders,
receipts, invoices, three-way match, risk checks, supplier profiles, dashboard, assistant, report, web app.

Next, in order:
1. Collect real, permissioned supplier documents; label them; measure extraction and matching.
2. Improve extraction on unseen wording (holdout recall 0.50) without tuning on the holdout.
3. Automated browser tests of the MVP scenario; run CI.
4. Production hardening: TLS, closed registration, password reset, retention, backups, job queue.
5. UAE: VAT category per line with effective dates, zero-rated and exempt handling, PINT AE e-invoice ingestion
   (confirm dates and rules with an authoritative source).
6. Arabic OCR model and layout; embeddings for matching, adopted only if they beat the current matcher.
