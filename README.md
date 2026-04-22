# Company Atlas

A production-shaped, multi-country **company search platform** over the 7.17M-row
[Free 7 Million Company Dataset](https://www.kaggle.com/datasets/peopledatalabssf/free-7-million-company-dataset).

- BM25 + optional **hybrid semantic** retrieval (Elasticsearch 8.13 kNN; RRF when available, with client-side fallback).
- **LLM query understanding** (`gpt-4o-mini`) with Redis cache and a deterministic fallback.
- Per-country tiered indices (top-10 + a `row` index) with locale-aware analyzers.
- FastAPI (Python 3.12) + Next.js 14 UI + Sentence-Transformers embedder microservice.
- OpenTelemetry traces, Prometheus metrics, structlog JSON logs.
- Docker Compose for local dev; Terraform + GitHub Actions for AWS deploy.

---

## Quickstart (local, 5 minutes)

Prereqs: Docker, Docker Compose, GNU Make. For UI dev you also need Node 20 + pnpm.

```bash
# 1. Copy env template
cp .env.example .env
# Optional: put your OpenAI key in .env to enable Part-2 LLM query understanding.
# Without a key the system gracefully falls back to the deterministic synonym expander.
# Semantic (vector) search is **off by default**; enable per-request via `X-Features: semantic`
# or set `FEATURE_SEMANTIC_RERANK=true` in `.env`.

# 2. Boot the stack (ES, Kibana, Redis, API, embedder, web, Prom, Grafana, Jaeger)
make up

# 3. Apply index templates, ILM, per-country indices + aliases
make es-bootstrap

# 4. Download the Kaggle CSV and place it at ./companies_sorted.csv, then:
make ingest-sample     # 100k rows, ~1 minute
# or:
make ingest-full       # full 7M rows; expect 30-60 minutes on a dev laptop

# 5. Visit:
#   - UI                     http://localhost:3000
#   - API docs (OpenAPI)     http://localhost:8000/docs
#   - Kibana (ES ops)        http://localhost:5601
#   - Prometheus             http://localhost:9090
#   - Grafana                http://localhost:3001  (admin / admin)
#   - Jaeger (traces)        http://localhost:16686
```

Stop with `make down`. Wipe volumes with `make nuke`.

---

## What to try in the UI

The UI mirrors the assessment's wireframe: a filter panel (industry facets,
size buckets, country codes, city, founding year range, tags) and a result
panel with pagination, sort, per-row tagging, and inline "expanded terms"
that show what the query-understanding stage did.

- Search "tech companies in california" — notice that results include
  "information technology and services" and "computer software" companies
  (the semantic match requirement) and that the US / California filter is
  inferred automatically.
- Click **+ tag** on any result to create a personal tag. Tags persist in Redis
  and show up in every subsequent result.

---

## Feature flags (quick curl examples)

Per-request flags are controlled via the `X-Features` header:

- `semantic`: enable query embeddings + kNN retrieval (hybrid with BM25 when available)
- `vector-only`: disable BM25 text clauses and run kNN-only (still respects filters)
- `llm`: enable LLM query understanding (requires `OPENAI_API_KEY`)
- Prefix with `-` to force-disable (e.g. `-semantic`)

Examples:

```bash
# Lexical only (default; FEATURE_SEMANTIC_RERANK=false in .env.example)
curl -s "http://localhost:8000/search?q=tech%20companies%20in%20california&page_size=5" | jq '.debug.used_semantic, .structured'

# Hybrid (BM25 + kNN)
curl -s "http://localhost:8000/search?q=tech%20companies%20in%20california&page_size=5" \
  -H "X-Features: semantic" | jq '.debug.used_semantic, .debug.es_query.body.knn'

# Vector-only (kNN only + filters)
curl -s "http://localhost:8000/search?q=tech%20companies%20in%20california&page_size=5" \
  -H "X-Features: semantic,vector-only" | jq '.debug.es_query.body.query.bool'

# Tag filter (intersection semantics when multiple tags are provided)
curl -s "http://localhost:8000/search?q=software&tags=shortlist&page_size=5" \
  -H "X-User-Id: u_demo" | jq '.total, .results[].tags'
```

## Caching + rate limiting (how it stays stable)

- **Rate limiting**: the API installs SlowAPI middleware (`apps/api/src/company_atlas_api/main.py`) with a
  default **per-IP** limit of `API_RATE_LIMIT_RPS` (default 120 rps). Exceeding this returns **HTTP 429**.
- **Embedding cache**: query vectors are cached in Redis (`EmbedderClient` in `apps/api/src/company_atlas_api/embeddings/client.py`)
  under keys `embed:v1:<sha1(text.strip().lower())>`, TTL 7 days.
- **LLM QU cache**: when OpenAI is enabled, structured QU is cached in Redis (see `apps/api/src/company_atlas_api/search/query/llm.py`).

To inspect cached query embeddings locally:

```bash
docker compose -f infra/docker/docker-compose.yml --env-file .env exec -T redis redis-cli SCAN 0 MATCH "embed:v1:*" COUNT 20
```

## Architecture

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for the full story. Summary:

```mermaid
flowchart LR
    UI[Next.js UI] -->|HTTPS| API[FastAPI Search API]
    API --> QU[QueryUnderstanding<br/>gpt-4o-mini + Redis cache]
    API --> Router[IndexResolver<br/>per-country alias]
    Router --> ES[(Elasticsearch 8.13<br/>companies_us, _in, ...,  _row)]
    API --> Emb[Embedder<br/>MiniLM-L6-v2]
    Emb --> API
    API --> Rank[HybridRanker<br/>BM25 + kNN via RRF]
    API --> Tags[(Redis<br/>tags + cache)]
    API -. traces/metrics/logs .-> Obs[OTel Collector<br/>Prom + Grafana + Jaeger + Kibana]
```

Each stage is a class with an explicit interface:

| Stage | Interface | Default impl |
|-------|-----------|--------------|
| Query understanding | `QueryUnderstanding` | `ChainedQueryUnderstanding([Llm..., Deterministic])` or deterministic-only when no OpenAI key |
| Index routing | `IndexResolver` | alias-per-tier + global `companies_all` |
| Retrieval | `SearchEngine` | `ElasticsearchEngine` (ES-side RRF when allowed; falls back to client-side fusion if blocked) |
| Reranking | `Reranker` | `IdentityReranker` (ES already did RRF); `LocalCosineReranker` for tests |
| Orchestration | `SearchPipeline` | composes the above |

---

## The three parts of the challenge

### Part 1 — Search running

- `GET/POST /search` with `q`, multi-valued `industry`, `size`, `country`, plus
  `city`, `founded_from/to`, `employees_min/max`, `tags`, `sort_by/order`,
  pagination. See `apps/api/src/company_atlas_api/api/search.py`.
- Facets (`industries`, `countries`, `size_ranges`) returned in every response.
- Strict Pydantic schemas, OpenAPI docs at `/docs`.
- Rate limiting via SlowAPI (`API_RATE_LIMIT_RPS`).

### Part 2 — Intelligent search

- `LlmQueryUnderstanding` (`apps/api/src/company_atlas_api/search/query/llm.py`)
  uses `gpt-4o-mini` with a strict JSON schema and Redis cache.
- `SynonymExpander` (`.../query/synonyms.py`) is the deterministic fallback and
  additionally ships to ES as a `synonym_graph` filter on `industry` (see
  `infra/elasticsearch/component_templates/companies-settings-base.json`). So
  even without an OpenAI key, "software" matches "information technology and services".
- Semantic recall: the query string is embedded via the embedder service, and
  the ES request includes a `knn` clause, fused against BM25.
- Feature flags via `X-Features: llm,semantic` or `-llm,-semantic` headers.
  - `X-Features: semantic,vector-only` runs **kNN-only** (plus filters) with no BM25 clauses.

### Part 3 — Going global

- `CountryRouter` / `IndexResolver` decide which alias to hit. Top 10 countries
  have dedicated indices (`companies_us`, `companies_in`, …); everything else
  goes to `companies_row`.
- Per-country analyzers (kuromoji for JP, smartcn for CN, german/french/etc.)
  declared in `infra/elasticsearch/country_overrides.json` and applied at
  bootstrap time.

Note: locale-specific analyzers for JP/CN require Elasticsearch analysis plugins.
The local Docker stack builds a small ES image that pre-installs `analysis-kuromoji`
and `analysis-smartcn` (see `infra/docker/elasticsearch/Dockerfile`).
- Localized size buckets (example: Japan) in
  `apps/api/src/company_atlas_api/domain/locale_profiles.py`.

---

## Scaling (60 RPS baseline, 10x headroom)

See [`docs/SCALING.md`](docs/SCALING.md). The k6 scenario at
`infra/k6/search_and_filter_parallel.js` hits **60 RPS on `/search` AND 60 RPS
on filter-only requests simultaneously** with thresholds `p95<300ms` and
`error_rate<1%`. Run with:

```bash
# Requires k6 (macOS: brew install k6)
make load
```

---

## Testing

```bash
make install         # uv sync for all Python workspaces
make test            # unit tests (fast, no docker)
make test-integration  # integration tests, needs Docker (testcontainers)
```

Unit tests cover:

- Country-code mapping (`test_country_codes.py`)
- Index routing (`test_index_resolver.py`)
- ES query DSL building incl. kNN + RRF (`test_query_builder.py`)
- Synonym / entity expansion (`test_synonyms.py`)
- Local cosine reranker (`test_local_cosine.py`)
- Tag service (fakeredis) (`test_tag_service.py`)
- LLM query understanding with a stub OpenAI (`test_llm_qu.py`)
- SearchPipeline with fake engine/embedder (`test_pipeline.py`)
- Endpoint routing with deps overridden (`test_search_api.py`)
- Ingest: normalizer + checkpoint (`apps/ingest/tests`)
- Embedder: HTTP surface with `FakeEncoder` (`apps/embedder/tests`)

Integration tests (run with `-m integration`) spin up real Elasticsearch via
`testcontainers-python`, run the bootstrapper, seed docs, and exercise the
pipeline end-to-end.

---

## Data pipeline

See [`docs/DATA_PIPELINE.md`](docs/DATA_PIPELINE.md) for the normalization rules
and runbook. The CLI (`apps/ingest`) streams the CSV row by row (no pandas),
normalizes, routes per country, bulks via `elasticsearch.helpers.parallel_bulk`,
and writes a checkpoint every chunk so re-runs resume cleanly.

---

## Observability

See [`docs/OBSERVABILITY.md`](docs/OBSERVABILITY.md). Every request emits a
trace (`search.pipeline.run` → `search.query.*` → `search.engine.elasticsearch`
→ …) visible in Jaeger at http://localhost:16686, and Prometheus metrics such
as `ca_search_hits_total`, `ca_llm_cache_total`, `ca_embed_cache_total`,
`ca_es_query_duration_seconds`, `ca_http_request_duration_seconds`.

---

## Deployment

Local-first: `make up` is all you need.

Cloud reference: [`infra/terraform/`](infra/terraform/) provisions AWS ECS
Fargate + Elastic Cloud + ElastiCache + ECR. GitHub Actions workflows in
`.github/workflows/` build + push images (`cd.yml`) and run nightly k6 smoke
load (`load-smoke.yml`). A manual-approval gate protects the `production`
environment.

---

## Repository layout

```
company-atlas/
├── apps/
│   ├── api/       FastAPI search API (Python)
│   ├── embedder/  sentence-transformers microservice
│   ├── ingest/    Streaming CSV -> ES CLI
│   └── web/       Next.js 14 UI
├── infra/
│   ├── docker/             docker-compose stack
│   ├── elasticsearch/      templates, ILM, synonyms
│   ├── terraform/          AWS IaC (opt-in)
│   └── k6/                 load scripts
├── docs/           ARCHITECTURE / SCALING / DATA_PIPELINE / OBSERVABILITY
├── .github/workflows/   ci, cd, load-smoke
├── Makefile
├── pyproject.toml       uv workspace root
└── README.md
```
