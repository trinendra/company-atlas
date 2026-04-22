FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/app/.cache/huggingface

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential curl git \
    && rm -rf /var/lib/apt/lists/*

COPY apps/embedder/pyproject.toml /app/apps/embedder/pyproject.toml
COPY apps/embedder/src /app/apps/embedder/src
RUN pip install --upgrade pip && pip install /app/apps/embedder

RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2')"

EXPOSE 8100
CMD ["uvicorn", "company_atlas_embedder.main:app", "--host", "0.0.0.0", "--port", "8100"]
