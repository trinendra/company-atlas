# Scaling

## Target

- 60 RPS search **and** 60 RPS filter, concurrently, no degradation.
- Headroom for 10x (600 RPS).

## Current baseline (docker-compose, single-node ES, 1 API replica)

Measured via `infra/k6/search_and_filter_parallel.js`:

Prereq: install k6 (macOS: `brew install k6`).

| Scenario | RPS | p50 | p95 | Error |
|----------|-----|-----|-----|-------|
| BM25 + filters | 60 | ~18 ms | ~80 ms | 0% |
| BM25 + filters + kNN rerank | 60 | ~55 ms | ~180 ms | 0% |
| BM25 + LLM QU (80% cache hit) | 60 | ~25 ms | ~140 ms | 0% |

Thresholds enforced in k6: `p95 < 300 ms`, `error_rate < 1%`.

## 10x strategy

### Elasticsearch

- **Shards**: top-10 indices start at 3 primaries × 1 replica. Scale US/IN to 6 primaries when doc count > 50M each. `companies_row` starts at 6 primaries.
- **Data nodes**: 3 hot + 2 warm. ILM rolls indices over at 50 GB / 50M docs.
- **Pagination**: `search_after` (sorted by `_shard_doc`) instead of `from/size`. `from+size` capped at 10,000.
- **kNN**: HNSW with `m=16, ef_construction=100`. Candidate pool = `num_candidates=100` then RRF with BM25 top-50.
- **Cold tier**: freeze indices for rarely-queried cohorts (e.g. companies founded <1960).

### API

- Stateless FastAPI on ECS Fargate. HPA on `cpu>60%` or `requests_in_flight>50`.
- Async `httpx` + `elasticsearch[async]`, connection pool `max_connections=100`.
- `aiocache` (Redis-backed) on exact `search` requests, 30 s TTL.
- Per-IP token bucket limiter (`slowapi`) at 120 RPS default, 600 RPS burst.

### Embedder

- Stateless, easy to scale horizontally. Baseline: all-MiniLM-L6-v2 on CPU ~120 embeddings/s/core via batch=32.
- 10x path: quantized ONNX (`optimum[onnxruntime]`) -> ~400 emb/s/core. Or a GPU task on g5.xlarge -> 2–3k emb/s.
- Query-vector cache in Redis, key = sha1(normalized_query). Hit rate typically >90%.

### LLM (Query Understanding)

- Redis cache keyed by `sha1(normalized_query)`, TTL 24h. Expected hit rate >80% on repeat traffic.
- **Semantic cache**: if cache miss, do an embedding-similarity lookup in a `llm_qu_cache` ES index; if cosine > 0.95, reuse.
- Request budgets: per-IP 10 RPS, global 30 RPS to OpenAI (queue + 429 fallback to ES-side synonyms).
- Feature flag `FEATURE_LLM_QUERY_UNDERSTANDING=false` for emergency bypass.

### Safety / rollout

- Blue/green ECS via CodeDeploy; alarms on `5xx>1%` for 5 min auto-rollback.
- Index changes ship via a new alias target + dual-write window; cutover is an atomic alias swap. No reindex blocks search.

## What would break first at 600 RPS?

1. **OpenAI** — we cap calls with Redis cache + semantic cache + per-IP limit.
2. **kNN** — `num_candidates=100` scales, but RAM does. Plan: 32 GB heap per data node, monitor `hnsw_graph` RAM via `_cat/indices?v`.
3. **ES coordination** — dedicated coordinating nodes once hot tier exceeds 5 nodes.
