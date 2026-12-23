# Architecture

A modular monolith: one API, one database, one web app.

```
Browser (React, TypeScript) --/api--> FastAPI --> PostgreSQL
                                        |-- file storage (local directory / volume)
                                        |-- parser process (PDF, spreadsheet, OCR), time and memory limited
```

## Backend modules (`backend/app`)
| Module | Responsibility |
|---|---|
| `routers/auth`, `routers/procurement`, `routers/operations` | HTTP, validation, permissions |
| `documents/layout` | file type check, text with positions from PDF, image, spreadsheet, CSV |
| `documents/parse` | rule-based classification, fields, line tables, provenance boxes |
| `documents/isolate` | runs parsing and page rendering in a child process with limits |
| `ingest` | turns a parsed document into records; checks permission and value ranges |
| `matching` | attribute extraction and fuzzy matching of line descriptions |
| `costing` | decimal cost calculation (VAT, discounts, delivery) |
| `scoring`, `comparison`, `report` | weighted ranking, comparison view, PDF report |
| `reconcile` | three-way match |
| `anomaly`, `risk` | price outliers and rule checks |
| `insights` | dashboard, supplier profile, question answering over database queries |

## Decisions
| Decision | Reason | Cost accepted |
|---|---|---|
| Monolith | one team, one deployable | OCR competes with requests for CPU |
| RapidOCR, not PaddlePaddle | same PP-OCR models, far smaller runtime | no PP-Structure layout model |
| Rules for extraction | every value traceable, no training data | weak on unseen wording (see evaluation) |
| Composite foreign keys with `org_id` | the database refuses cross-tenant links | more verbose models |
| Weighted sum, not a learned ranker | explainable; no labelled outcomes exist | weights are a judgement |
| Robust z-score for price outliers | best on the synthetic test and exactly explainable | univariate only |
| Question answering by intent | numbers come only from queries | answers a fixed set of question types |
| Parsing in a child process (forkserver) | a hostile file cannot stall or exhaust the API | Unix only |
| Background tasks in the API process | no queue to operate | a restart loses in-flight extraction; reprocess it |

## Request flow for a document
Upload (permission, size, content sniffing) → stored by hash → background extraction → fields and lines with
page and box → record created if the uploader may create that record type → person reviews and corrects.
