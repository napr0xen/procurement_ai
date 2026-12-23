# ProcureVision AI

Procurement intelligence for UAE SMEs and mid-market buyers: read supplier documents, compare quotations
on a like-for-like basis, match purchase order / delivery / invoice, and flag risks with evidence.

**Status: MVP / capstone build. Not production-ready and not certified for UAE tax compliance.**
See [docs/REQUIREMENTS_TRACEABILITY.md](docs/REQUIREMENTS_TRACEABILITY.md) for what is and is not done.

## Demo

**[▶ Try the demo](https://napr0xen.github.io/procurement_ai/)** — a read-only static copy of the interface with synthetic data. Uploads, matching and approvals need the app running locally.

![Tour of ProcureVision: dashboard, document centre, a procurement request and its quotation comparison](docs/demo/tour.gif)

Captured locally with synthetic data from `scripts.seed_demo`. Full-size screenshots: [dashboard](docs/demo/dashboard.png) · [document centre](docs/demo/documents.png) · [request](docs/demo/comparison.png) · [quotation ranking](docs/demo/ranking.png)

To run it, follow [Run with Docker](#run-with-docker) or [Run for development](#run-for-development), then [Demo scenario](#demo-scenario-synthetic-data).

## Run with Docker

Copy `.env.example` to `.env` and set `POSTGRES_PASSWORD` and `PV_SECRET_KEY` (`openssl rand -hex 32` each).

```bash
docker compose up -d --build
```

Open http://localhost:8080 and register an organisation.

## Run for development

Needs Python 3.12 with `uv`, Node 24+, and Docker (for PostgreSQL).

```bash
docker run -d --name procurevision-db -e POSTGRES_USER=pv -e POSTGRES_PASSWORD=devpass -e POSTGRES_DB=pv -p 127.0.0.1:55432:5432 postgres:17-alpine
```

```bash
docker exec procurevision-db createdb -U pv pv_test
```

In `backend/`, create `.env` with `PV_SECRET_KEY` (32+ characters), then:

```bash
uv sync
```

```bash
uv run alembic upgrade head
```

```bash
uv run uvicorn app.main:app --port 8000
```

In `frontend/`:

```bash
npm ci
```

```bash
npm run dev
```

## Demo scenario (synthetic data)

With the API running, add `PV_DEMO_PASSWORD` (10+ characters) to `backend/.env`, then in `backend/`:

```bash
uv run python -m scripts.seed_demo
```

It creates `admin@demo.example` and `approver@demo.example` and a request for 50 laptops with docks.

1. Sign in as the administrator and open the request.
2. Compare the three quotations (PDF, scanned image, USD spreadsheet). The cheapest one is not eligible:
   it offers Windows 11 Home and states no warranty.
3. The USD quotation cannot be compared until you record an exchange rate (for example 3.6725).
4. Use "View source" to see where a value was read from, and "Correct data" to fix it.
5. Send the recommended quotation for approval; sign in as the approver to decide.
6. In the Document centre upload `data/samples/purchase_order.pdf`, `goods_received_note.pdf` and `invoice.pdf`
   (50 ordered, 45 received, 50 invoiced), then run the three-way match.

## Documents

[PRD](docs/PRD.md) · [Architecture](docs/ARCHITECTURE.md) · [Database](docs/DATABASE_SCHEMA.md) ·
[API](docs/API_SPECIFICATION.md) · [ML research](docs/ML_RESEARCH.md) · [Model evaluation](docs/MODEL_EVALUATION.md) ·
[Security](docs/SECURITY.md) · [Testing](docs/TESTING.md) · [Deployment](docs/DEPLOYMENT.md) ·
[Roadmap](docs/IMPLEMENTATION_ROADMAP.md) · [Traceability](docs/REQUIREMENTS_TRACEABILITY.md) ·
[Changelog](docs/CHANGELOG.md) · [Verification report](docs/VERIFICATION_REPORT.md) · research in `docs/research/`
