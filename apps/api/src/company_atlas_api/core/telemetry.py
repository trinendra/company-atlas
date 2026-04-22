"""OpenTelemetry + Prometheus bootstrap.

We keep telemetry initialization optional and idempotent so tests
can run without any collectors set up.
"""

from __future__ import annotations

from fastapi import FastAPI

from company_atlas_api.core.logging import get_logger
from company_atlas_api.core.search_metrics import SearchMetricsRecorder
from company_atlas_api.core.settings import Settings

log = get_logger(__name__)


def setup_telemetry(app: FastAPI, settings: Settings) -> None:
    """Install OTel tracer + auto-instrumentation + Prom /metrics route."""
    _install_prometheus(app, settings)
    if not settings.otel_exporter_otlp_endpoint:
        log.info("otel_skipped", reason="no_endpoint_configured")
        return
    try:
        from opentelemetry import trace
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.instrumentation.elasticsearch import ElasticsearchInstrumentor
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
        from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
        from opentelemetry.instrumentation.redis import RedisInstrumentor
        from opentelemetry.sdk.resources import SERVICE_NAME, Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor

        resource = Resource.create({SERVICE_NAME: settings.otel_service_name, "deployment.environment": settings.env})
        provider = TracerProvider(resource=resource)
        provider.add_span_processor(
            BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{settings.otel_exporter_otlp_endpoint}/v1/traces"))
        )
        trace.set_tracer_provider(provider)

        FastAPIInstrumentor.instrument_app(app)
        HTTPXClientInstrumentor().instrument()
        ElasticsearchInstrumentor().instrument()
        RedisInstrumentor().instrument()
        log.info("otel_installed", endpoint=settings.otel_exporter_otlp_endpoint)
    except Exception as exc:
        log.warning("otel_failed", error=str(exc))


def _install_prometheus(app: FastAPI, settings: Settings) -> None:
    from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Counter, Histogram, generate_latest
    from starlette.responses import Response

    registry = CollectorRegistry(auto_describe=True)
    app.state.metrics_registry = registry

    app.state.metric_http_requests = Counter(
        "ca_http_requests_total",
        "HTTP requests by method/path/status.",
        ["method", "path", "status"],
        registry=registry,
    )
    app.state.metric_http_duration = Histogram(
        "ca_http_request_duration_seconds",
        "HTTP request duration (seconds).",
        ["method", "path"],
        registry=registry,
    )
    app.state.metric_search_hits = Counter(
        "ca_search_hits_total",
        "Search hits returned.",
        ["tier"],
        registry=registry,
    )
    app.state.metric_llm_cache = Counter(
        "ca_llm_cache_total",
        "LLM QU cache hits/misses.",
        ["outcome"],
        registry=registry,
    )
    app.state.metric_embed_cache = Counter(
        "ca_embed_cache_total",
        "Embedder cache hits/misses.",
        ["outcome"],
        registry=registry,
    )
    app.state.metric_es_query = Histogram(
        "ca_es_query_duration_seconds",
        "Elasticsearch search call duration (seconds).",
        registry=registry,
    )
    _search_req = Counter(
        "ca_search_requests_total",
        "Search pipeline finished (success or error), by feature flags.",
        ["outcome", "llm", "semantic_on", "vector_used"],
        registry=registry,
    )
    _search_dur = Histogram(
        "ca_search_duration_seconds",
        "End-to-end search handler duration (QU + embed + ES + shape), in seconds.",
        ["outcome"],
        registry=registry,
        buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0),
    )
    app.state.search_metrics = SearchMetricsRecorder(_search_req, _search_dur)

    @app.get(settings.prometheus_metrics_path, include_in_schema=False)
    def _metrics() -> Response:
        return Response(generate_latest(registry), media_type=CONTENT_TYPE_LATEST)
