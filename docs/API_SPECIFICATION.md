# API specification

All paths are under `/api`. JSON in and out, except upload (multipart) and file downloads.
Authenticate with `Authorization: Bearer <token>` from `/auth/login` (only health, register and login are open).
Errors: `{"detail": ...}` with 401, 403, 404 (also for another organisation's records), 409, 413, 422, 429.

Interactive schema with request bodies: run the API and open `/docs`.

| Method | Path | Operation |
|---|---|---|
| GET | `/api/health` | Health |
| POST | `/api/auth/register` | Register |
| POST | `/api/auth/login` | Login |
| GET | `/api/auth/me` | Me |
| GET | `/api/users` | Users |
| POST | `/api/users` | Create User |
| PATCH | `/api/users/{user_id}` | Update User |
| GET | `/api/roles` | Roles |
| PUT | `/api/roles/{role_id}` | Update Role |
| PATCH | `/api/organisation` | Update Org |
| GET | `/api/audit` | Audit Log |
| GET | `/api/suppliers` | Suppliers |
| POST | `/api/suppliers` | Create Supplier |
| PUT | `/api/suppliers/{supplier_id}` | Update Supplier |
| POST | `/api/suppliers/{supplier_id}/contacts` | Add Contact |
| GET | `/api/requests` | Requests |
| POST | `/api/requests` | Create Request |
| GET | `/api/requests/{request_id}` | Request Detail |
| PUT | `/api/requests/{request_id}/weights` | Request Weights |
| GET | `/api/weights` | Org Weights |
| PUT | `/api/weights` | Set Org Weights |
| GET | `/api/exchange-rates` | Exchange Rates |
| POST | `/api/exchange-rates` | Add Rate |
| GET | `/api/documents` | Documents |
| POST | `/api/documents` | Upload |
| GET | `/api/documents/{doc_id}` | Document |
| GET | `/api/documents/{doc_id}/file` | Original |
| GET | `/api/documents/{doc_id}/pages/{page}` | Page Image |
| POST | `/api/documents/{doc_id}/reprocess` | Reprocess |
| GET | `/api/quotations` | Quotations |
| PATCH | `/api/quotations/{quotation_id}` | Correct Quotation |
| PATCH | `/api/quotation-lines/{line_id}` | Correct Line |
| POST | `/api/quotations/{quotation_id}/lines` | Add Line |
| GET | `/api/requests/{request_id}/comparison` | Comparison |
| GET | `/api/requests/{request_id}/report.pdf` | Report |
| POST | `/api/requests/{request_id}/approvals` | Request Approval |
| POST | `/api/approvals/{approval_id}/decision` | Decide |
| GET | `/api/purchase-orders` | Orders |
| POST | `/api/purchase-orders` | Create Order |
| POST | `/api/approvals/{approval_id}/purchase-order` | Order From Approval |
| POST | `/api/purchase-orders/{po_id}/receipts` | Create Receipt |
| GET | `/api/invoices` | Invoices |
| POST | `/api/invoices` | Create Invoice |
| POST | `/api/invoices/{invoice_id}/reconcile` | Run Reconciliation |
| POST | `/api/invoices/{invoice_id}/status` | Invoice Status |
| GET | `/api/alerts` | Alerts |
| POST | `/api/alerts/scan` | Scan Alerts |
| POST | `/api/alerts/{alert_id}/review` | Review Alert |
| GET | `/api/dashboard` | Dashboard |
| GET | `/api/suppliers/{supplier_id}/profile` | Profile |
| POST | `/api/assistant` | Assistant |
