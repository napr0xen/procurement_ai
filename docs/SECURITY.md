# Security

## In place
| Control | How |
|---|---|
| Passwords | Argon2; constant-time path for unknown accounts |
| Sessions | signed JWT, 8 h; user, role and active flag re-read on every request |
| Authorisation | permission checked on the server; uploading a document that creates a record needs that record's permission |
| Tenant isolation | every query scoped by organisation; composite foreign keys; other organisations' ids give 404 |
| Segregation of duties | no approval of one's own request; justification needed for a non-top or blocked offer |
| Uploads | content sniffing, 15 MB, page, pixel, row and cell limits; files served back with nosniff |
| Parser isolation | time limit (180 s), memory limit (2.5 GB), two uploads and one page view at once; waiting holds no database connection; a busy viewer returns 503; no per-organisation limit, so one tenant can fill the queue |
| Untrusted content | document text is parsed by rules and never executed or sent to a model |
| Rate limiting | login and registration: per address and account, per address, and per account for login; in process |
| Secrets | environment only; the API will not start with a short key |
| Errors and logs | generic 500; no request bodies logged |
| Audit | changes, approvals and corrections recorded |

## Known gaps — fix before real data
- Registration is open to anyone who can reach the server.
- No password reset, multi-factor authentication or token revocation (deactivating a user does block them).
- Token kept in `sessionStorage`, readable by script if an XSS flaw existed; the Docker web server sends a CSP.
- No TLS: terminate it in front of the containers.
- Files are not virus-scanned and not encrypted at rest by the application.
- No retention or deletion controls (UAE record retention is typically years; confirm with an adviser).
- Audit rows are ordinary database rows, not tamper-evident.
- Rate limiter does not survive restarts or span processes.
- Any signed-in user with read access can trigger a risk scan.
- The parser process limits time and memory but is **not a sandbox**: it runs as the same user with the same
  files and environment. The memory check is polled, so a very fast allocation can overshoot.
- The per-account login limit lets someone lock a known account out for a minute at a time.
- No penetration test. Dependencies are locked but not audited for known vulnerabilities.

## Review
An independent code review found nine defects (permissions on upload, scoring, order totals, stale
reconciliation, value checks, unknown currency, concurrency, spreadsheet size). All were fixed;
seven have regression tests in `tests/test_review_findings.py`. The duplicate-order-line and concurrency
fixes: the former is covered by the order-total test, the **row locks have no concurrency test**.
No cross-tenant path was reported.

A later automated security review of the first commit flagged five issues. Four are fixed with code (upload
reprocessing permission, audit attribution, slow text patterns, login limits); PDF memory exhaustion was closed later (below).

A second pass flagged three more. Retyping a document with linked finance records now needs finance, and a
cubic lead-time pattern (87 s on a crafted file) is bounded. The account lockout tradeoff above is kept.

A third pass found that long space runs and very wide rows still stalled parsing; both are now bounded.
Parsing and page rendering now also run in a separate process with a time and memory limit, so a file that
slips past the pattern limits, or a PDF that expands without bound, is stopped.
