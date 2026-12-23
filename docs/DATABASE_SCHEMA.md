# Database schema

PostgreSQL 17. Source of truth: `backend/app/models.py` and `backend/migrations/`.

| Area | Tables |
|---|---|
| Tenancy and access | organisations, roles, role_permissions, users, audit_events |
| Suppliers and products | suppliers, supplier_contacts, products, product_specifications |
| Sourcing | procurement_requests, request_items, evaluation_criteria, exchange_rates, supplier_quotations, quotation_lines, supplier_evaluations, approvals |
| Documents | documents, extraction_runs, extracted_fields |
| Fulfilment | purchase_orders, purchase_order_lines, goods_receipts, goods_receipt_lines, invoices, invoice_lines, reconciliations |
| Risk | anomaly_alerts |

## Integrity
- Each tenant table has `org_id` and `UNIQUE(org_id, id)`. References between tenant tables are composite
  `(org_id, x_id)`, so a row cannot point into another organisation.
- CHECK constraints: positive quantities, non-negative prices, discount 0–100, rejected ≤ received,
  positive exchange rates.
- Partial unique indexes: one active approval per request; one purchase order created from a request's approval.
- Money is `NUMERIC`, never floating point.
- JSON is used for extraction positions and result snapshots; business values are columns.

## Migrations
`039b6c2715f9` initial schema; `94fdc0b63409` header charges, value checks, uniqueness. Autogeneration does
not detect CHECK constraints: add them to the migration by hand.

Row-level security is not enabled; isolation relies on the application filter plus the composite keys.
