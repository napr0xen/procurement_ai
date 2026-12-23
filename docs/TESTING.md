# Testing

```bash
cd backend && uv run pytest -q
```

```bash
cd backend && uv run ruff check app ml tests scripts
```

```bash
cd frontend && npm run build && npm test
```

Tests wipe the database named in `PV_TEST_DATABASE_URL` (default `pv_test`, must end in `_test`).

| File | Tests | Covers |
|---|---|---|
| `tests/test_logic.py` | 16 | matching, specification differences, cost, scoring, payment terms, parsing |
| `tests/test_api.py` | 13 | MVP scenario, provenance and correction, scans, XLS, exchange rates, hostile files, prompt text in documents, tenancy, roles, rate limit, approval to three-way match |
| `tests/test_review_findings.py` | 15 | review and security-review regressions |
| `tests/test_isolate.py` | 7 | parser process: time limit, memory limit, crash, failed-document status |
| `frontend/src/app.test.tsx` | 4 | money display, errors, navigation by role |

There are **no automated browser end-to-end tests**. The main screens were exercised by hand
(see the verification report). CI (`.github/workflows/ci.yml`) runs on each push.
