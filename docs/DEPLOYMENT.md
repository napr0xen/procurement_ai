# Deployment

`docker compose up -d --build` starts PostgreSQL, the API (runs migrations on start) and nginx serving the web
app on `127.0.0.1:8080`. OCR models are fetched at image build time.

| Variable | Default | Meaning |
|---|---|---|
| `POSTGRES_PASSWORD` | required | database password (compose) |
| `PV_SECRET_KEY` | required, 32+ characters | token signing |
| `PV_DATABASE_URL` | local dev | database |
| `PV_STORAGE_DIR` | `storage` | uploaded files |
| `PV_MAX_UPLOAD_MB` | 15 | nginx allows 16 MB; raise both |
| `PV_MAX_PAGES` | 20 | pages per document |
| `PV_TOKEN_MINUTES` | 480 | session length |
| `PV_PARSE_TIMEOUT_SECONDS` | 180 | per document |
| `PV_PARSE_MEMORY_MB` | 2500 | per parser; a 20-page scan peaks near 1,600 MB |
| `PV_PARSE_WORKERS` | 2 | uploads parsed at once; page views add one; size the host for (workers + 1) × memory |
| `PV_VIEW_TIMEOUT_SECONDS` | 60 | rendering one page for the viewer |

Health: `GET /api/health` (checks the database).

Before exposing it: TLS, restrict registration, back up the `db` and `documents` volumes and test a restore,
and decide where data must reside. Run one API process, or move the rate limiter and the extraction queue to shared
services first. Upgrading with existing data: the second migration adds constraints and unique indexes, which
fail if the data already breaks them.
