# Observability

## Telemetry pillars

| Pillar | Tool | Where |
|--------|------|-------|
| Traces | OpenTelemetry -> OTLP Collector -> Jaeger | http://localhost:16686 |
| Metrics | Prometheus | http://localhost:9090 |
| Dashboards | Grafana | http://localhost:3001 (admin/admin) |
| Logs | `structlog` JSON -> stdout; Kibana for ES | http://localhost:5601 |

## Span taxonomy (API)

- `search.pipeline.run` (root per request)
  - `search.query.parse`
  - `search.query.llm_qu` (attrs: `cache.hit`, `llm.tokens`)
  - `search.engine.elasticsearch` (attrs: `index`, `hits.total`, `es.took_ms`)
  - `search.ranking.hybrid` (attrs: `rerank.n`, `embed.cache.hit`)
  - `search.result.enrich_tags`

## Metrics (Prometheus)

- `ca_http_requests_total{method,path,status}`
- `ca_http_request_duration_seconds{method,path}` (histogram)
- `ca_search_hits{tier}` (counter; tier=us|in|...|row|all)
- `ca_llm_cache_hits_total` / `ca_llm_cache_misses_total`
- `ca_embed_cache_hits_total` / `ca_embed_cache_misses_total`
- `ca_es_query_duration_seconds`
- `ca_openai_tokens_total{model}`
- `ca_search_requests_total{outcome,llm,semantic_on,vector_used}` (search pipeline outcomes)
- `ca_search_duration_seconds{outcome}` (end-to-end search duration)

## Runtime guardrails

### Rate limiting (SlowAPI)

The API enforces a default per-IP limit of `API_RATE_LIMIT_RPS` requests/second via SlowAPI middleware
(`apps/api/src/company_atlas_api/main.py`). When exceeded, the API returns **HTTP 429** with:

```json
{"error":{"code":"rate_limited","message":"..." }}
```

## Log fields

Every log line is JSON with at minimum: `ts`, `level`, `logger`, `msg`, `service`, `env`, `trace_id`, `span_id`, `request_id`.

## SLOs

| SLO | Target |
|-----|--------|
| `/search` availability | 99.5% / 30d |
| `/search` p95 latency (BM25) | < 150 ms |
| `/search` p95 latency (hybrid) | < 300 ms |
| Error rate | < 0.5% |
