FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY apps/ingest/pyproject.toml /app/apps/ingest/pyproject.toml
COPY apps/ingest/src /app/apps/ingest/src
RUN pip install --upgrade pip && pip install /app/apps/ingest

ENTRYPOINT ["python", "-m", "company_atlas_ingest.cli"]
CMD ["--help"]
