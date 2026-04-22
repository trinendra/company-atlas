# Architecture

See `README.md` for the quickstart. This document focuses on the "why" of the architecture.

## Components

| Component | Tech | Responsibility |
|-----------|------|----------------|
| `apps/api` | FastAPI + Pydantic v2 | Public search API, query understanding, orchestration, tagging |
| `apps/embedder` | FastAPI + sentence-transformers | Batched text -> 384-dim vector |
| `apps/ingest` | Typer CLI | Streaming CSV -> Elasticsearch bulk with per-country routing |
| `apps/web` | Next.js 14 | UI (filters, results, tags) |
| Elasticsearch 8.13 | managed or docker | Primary index; BM25 + kNN hybrid |
| Redis 7 | docker / ElastiCache | LLM cache, rate limits, tags |
| OpenAI `gpt-4o-mini` | SaaS | Natural-language -> structured filter JSON (optional, cached) |

## Design principles

1. **Safety-first deployments** — stateless services, blue/green via ECS CodeDeploy, feature flags (`X-Features`) for semantic + LLM paths.
2. **Observability** — OpenTelemetry traces, Prometheus metrics, structlog JSON logs, Kibana for ES ops.
3. **Testability** — every pipeline stage is a class with an interface; testcontainers for real ES.
4. **Everything-as-code** — index templates, ILM, synonyms, Terraform, compose, CI all live in the repo.
5. **Separation of concerns** — `query` (parse) / `engine` (search) / `ranking` (merge/score) / `api` (routes). Each layer swappable.

## Feature flags (per request)

`/search` accepts an optional `X-Features` header (comma-separated tokens):

- **`semantic`**: embed the query and enable kNN retrieval
- **`vector-only`**: disable BM25 text clauses and run kNN-only (still respects filters)
- **`llm`**: enable OpenAI query understanding (requires `OPENAI_API_KEY`)
- **`-semantic` / `-llm`**: force-disable a feature for the request

Default behavior is controlled by env flags in `Settings` (`apps/api/src/company_atlas_api/core/settings.py`).
Semantic is **off by default** in this repo.

## Search pipeline

See the mermaid diagram in `README.md`. The orchestrator `SearchPipeline` composes:

- `QueryParser` — structured inputs from the UI.
- `LlmQueryUnderstanding` — NL -> `StructuredQuery` via strict JSON schema.
- `DeterministicQueryUnderstanding` — deterministic `SynonymExpander` (industry + locale inference) when LLM is off.
- `CountryRouter` / `IndexResolver` — pick the right alias (per-country top-10 or `companies_row`).
- `ElasticsearchEngine` — runs BM25 + filters + optional kNN. Uses ES-side RRF when available; otherwise falls back to client-side RRF fusion.
- `HybridRanker` — conceptual: when client-side fusion is used, ties are broken deterministically (employee estimate, name, id).
- `ResultProcessor` — shapes hits into `CompanyResult` DTOs and enriches with user tags.

## Tags (personalization layer)

Tags are stored in Redis (not Elasticsearch) and used for:

- **Enrichment**: results are annotated with your tags (so the UI can render `#shortlist`, etc.)
- **Filtering**: if you pass `tags=...` on `/search`, the API resolves matching company ids from Redis and applies an ES `ids` filter.

Redis key layout is documented in `apps/api/src/company_atlas_api/tagging/service.py`.

## Rate limiting

The API uses SlowAPI middleware (`apps/api/src/company_atlas_api/main.py`) to apply a default per-IP
rate limit of `API_RATE_LIMIT_RPS` requests/second (HTTP 429 on exceed).

## Multi-country (Part 3)

We operate **per-country indices for the top 10 countries** and a single `companies_row` index for the rest, fronted by aliases:

```
companies_all   -> companies_us, companies_in, ..., companies_row
companies_us    -> companies_us_000001
...
```

This lets us:

- Swap analyzers per locale (e.g. kuromoji for JP, smartcn for CN, german stemmer for DE) via
  `infra/elasticsearch/country_overrides.json` applied at bootstrap/index-creation time.
  (JP/CN require ES analysis plugins; local Docker ES image installs them.)
- Ship country-specific synonym files.
- Scale hot countries (US/IN) independently (more shards).
- Encode localized size buckets in `apps/api/src/company_atlas_api/domain/locale_profiles.py`.
