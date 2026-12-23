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

Health: `GET /api/health` (checks the database).

Before exposing it: TLS, restrict registration, back up the `db` and `documents` volumes and test a restore,
and decide where data must reside. Run one API process, or move the rate limiter and extraction to shared
services first. Upgrading with existing data: the second migration adds constraints and unique indexes, which
fail if the data already breaks them.
