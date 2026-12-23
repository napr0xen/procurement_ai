FROM python:3.12-slim
# OpenCV runtime libraries used by the OCR engine
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
COPY alembic.ini ./
COPY migrations ./migrations
COPY app ./app
# Fetch OCR models at build time so the running container needs no network access for them.
RUN .venv/bin/python -c "from app.documents.layout import _ocr_engine; _ocr_engine()"
RUN useradd --system pv && mkdir -p /data && chown pv /data
USER pv
ENV PV_STORAGE_DIR=/data PATH=/app/.venv/bin:$PATH
EXPOSE 8000
HEALTHCHECK CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health')"
# Only the reverse proxy can reach this port, so its forwarded client address is trusted for rate limiting.
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000 --forwarded-allow-ips='*'"]
