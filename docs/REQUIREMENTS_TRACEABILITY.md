# Requirements traceability

Status: Done = built and verified as stated; Partial; Not done.

| ID | Requirement | Status | Workstream | Verification | Evidence / note |
|---|---|---|---|---|---|
| DOC-01 | Upload PDF, scanned PDF, PNG, JPEG, XLSX, XLS, CSV | Partial | DOC | API test | PDF, scan, PNG, XLSX, XLS, CSV tested; JPEG has no own test |
| DOC-02 | Classify requisition, RFQ, quotation, PO, GRN, invoice | Done | DOC | synthetic eval | quotation, PO, GRN, invoice exercised; requisition and RFQ classified and stored only, no test |
| DOC-03 | Extract fields and lines with confidence and provenance | Done | DOC | tests | test_original_and_provenance_remain_and_corrections_are_audited |
| DOC-04 | Missing fields, human correction, reprocessing | Partial | DOC | tests, manual | quotation correction tested; reprocess tested; no correction screen for PO, GRN, invoice records |
| DOC-05 | Accuracy on real documents | Not done | DOC | - | synthetic only |
| MAT-01 | Normalise and match equivalent products; never merge uncertain ones | Done | MAT | unit and API tests | test_logic matching cases; test_uncertain_match_waits_for_a_person |
| MAT-02 | Semantic embedding matching | Not done | MAT | - | see ML_RESEARCH |
| CMP-01 | Comparable totals with VAT, discount, delivery | Done | CMP | tests | test_cost_*; test_order_matches_the_approved_total_and_has_one_line_per_item |
| CMP-02 | Multi-currency with recorded rate and time | Done | CMP | test, manual | test_missing_exchange_rate_is_not_assumed |
| CMP-03 | Configurable weighted score, explanation, missing data, confidence | Done | CMP | tests | test_cheapest_but_non_compliant_is_not_recommended; test_missing_is_neutral_and_visible |
| CMP-04 | Downloadable report | Done | CMP | API test, manual view | test_mvp_acceptance_scenario |
| CMP-05 | Original beside extracted data | Partial | CMP | manual | source viewer with highlight opens as a panel |
| RSK-01 | Price anomaly, rules, discrepancies kept separate with evidence | Done | RSK | eval, API test, manual | ml/eval_anomaly.py |
| RSK-02 | SHAP explanations, supervised model | Not done | RSK | - | no labels; z-score explained directly |
| RCN-01 | Three-way match with tolerances, exposure, next action, no payment | Done | RCN | API test, manual | test_approval_needs_a_second_person_then_three_way_match |
| SUP-01 | Profile from observed history only | Done | SUP | manual, code | score appears only after 3 observed outcomes; no dedicated test |
| AST-01 | Grounded tenant-aware assistant with citations | Partial | AST | manual | fixed question types; not an LLM; only MVP path spot-checked |
| UAE-01 | AED, configurable VAT 5%, TRN 15 digits | Done | UAE | tests, code | organisation settings |
| UAE-02 | Per-line VAT category, zero-rated, exempt | Not done | UAE | - | - |
| UAE-03 | Arabic documents | Partial | UAE | - | digits and keywords only; untested; no Arabic OCR |
| UAE-04 | E-invoicing (PINT AE) | Not done | UAE | - | roadmap |
| SEC-01 | Authentication, roles, rate limit | Done | SEC | API tests | test_roles_and_authentication; test_login_is_rate_limited |
| SEC-02 | Tenant isolation | Done | SEC | API tests, review | test_tenants_cannot_see_each_other; test_database_refuses_cross_tenant_references |
| SEC-03 | Upload limits and hostile files; document text never obeyed | Done | SEC | API tests | test_hostile_uploads_are_rejected; test_document_text_is_never_obeyed |
| SEC-04 | Audit log | Done | SEC | API test | corrections audited |
| SEC-05 | Retention controls | Not done | SEC | - | - |
| UI-01 | Fifteen screens | Partial | UI | manual | screens exist; several actions not clicked (see verification report) |
| UI-02 | Loading, error, empty states; confirmations | Partial | UI | code, 4 tests | not audited screen by screen |
| UI-03 | Accessibility | Partial | UI | code | no audit |
| DAT-01 | Schema with constraints and migrations | Done | DAT | alembic check, tests | No new upgrade operations |
| OPS-01 | Docker compose, health checks, env config | Done | OPS | manual run | stack started; scanned quotation processed in container |
| OPS-02 | CI | Done | OPS | GitHub Actions | passes on push |
| QA-01 | Automated browser end-to-end tests | Not done | QA | - | manual only |
| QA-02 | ML metrics for matching, ranking, reconciliation | Not done | QA | - | see MODEL_EVALUATION |
| DOCS-01 | Required documents | Done | DOCS | file list | docs/ |
