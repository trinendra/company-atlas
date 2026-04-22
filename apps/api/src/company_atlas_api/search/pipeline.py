"""SearchPipeline: orchestrates query understanding, retrieval, ranking.

Dependency-injected so every collaborator can be swapped in tests.
The pipeline is intentionally small; if logic grows here, it should
be pushed down into a collaborator.
"""

from __future__ import annotations

from typing import TYPE_CHECKING
from time import perf_counter
from typing import Any

from company_atlas_api.core.logging import get_logger
from company_atlas_api.core.search_metrics import SearchMetricsRecorder
from company_atlas_api.domain.enums import SortField, TierCountry
from company_atlas_api.domain.models import (
    CompanyResult,
    Facets,
    Locality,
    SearchQuery,
    SearchResponse,
    StructuredQuery,
)
from company_atlas_api.embeddings.client import EmbedderClient, EmbedderUnavailable
from company_atlas_api.search.engine.base import SearchEngine
from company_atlas_api.search.query.base import QueryUnderstanding
from company_atlas_api.search.ranking.base import Reranker

if TYPE_CHECKING:  # pragma: no cover
    from company_atlas_api.tagging.service import TagService

log = get_logger(__name__)

# Avoid huge log lines for pathological queries; enough for ops/debug.
_MAX_LOG_TEXT: int = 300
_MAX_LIST: int = 50


def _clip(s: str | None, n: int = _MAX_LOG_TEXT) -> str | None:
    if s is None:
        return None
    t = s.strip()
    if len(t) <= n:
        return t
    return t[: n - 1] + "…"


def _search_log_fields(
    query: SearchQuery,
    features: PipelineFeatures,
    structured: StructuredQuery | None,
    *,
    total_hits: int | None,
    took_ms: int | None,
    indices_queried: list[str] | None,
    semantic_vector_used: bool,
    es_took_ms: int | None = None,
) -> dict[str, Any]:
    f = query.filters
    st_c = list(structured.countries)[:_MAX_LIST] if structured is not None else list(f.countries)[:_MAX_LIST]
    return {
        "q": _clip(query.q),
        "intent_text": _clip(structured.intent_text) if structured is not None else None,
        "structured_countries": st_c,
        "filter_countries": list(f.countries)[:_MAX_LIST],
        "filter_industries": list(f.industries)[:_MAX_LIST],
        "filter_size_ranges": [str(x) for x in f.size_ranges][:20],
        "filter_city": _clip(f.city) if f.city else None,
        "structured_city": _clip(structured.city) if structured and structured.city else None,
        "page": query.page,
        "page_size": query.page_size,
        "sort_by": query.sort_by.value,
        "sort_order": query.sort_order.value,
        "tags_filter": list(f.tags)[:_MAX_LIST],
        "feature_llm": features.llm_qu,
        "feature_semantic": features.semantic,
        "semantic_vector_used": semantic_vector_used,
        "total_hits": total_hits,
        "took_ms": took_ms,
        "es_took_ms": es_took_ms,
        "indices_queried": (indices_queried or [])[:_MAX_LIST],
    }


class PipelineFeatures:
    """Resolved feature toggles for a single request."""

    __slots__ = ("llm_qu", "semantic", "vector_only")

    def __init__(self, *, llm_qu: bool, semantic: bool, vector_only: bool = False) -> None:
        self.llm_qu = llm_qu
        self.semantic = semantic
        self.vector_only = vector_only


class SearchPipeline:
    def __init__(
        self,
        *,
        query_understanding: QueryUnderstanding,
        fallback_query_understanding: QueryUnderstanding,
        engine: SearchEngine,
        reranker: Reranker,
        embedder: EmbedderClient | None,
        tag_enricher: "TagEnricher | None" = None,
        tag_service: "TagService | None" = None,
        search_metrics: SearchMetricsRecorder | None = None,
    ) -> None:
        self._qu = query_understanding
        self._qu_fallback = fallback_query_understanding
        self._engine = engine
        self._reranker = reranker
        self._embedder = embedder
        self._tags = tag_enricher
        self._tag_service = tag_service
        self._search_metrics = search_metrics

    async def run(
        self,
        query: SearchQuery,
        features: PipelineFeatures,
    ) -> SearchResponse:
        started = perf_counter()
        query_vector: list[float] | None = None
        structured: StructuredQuery | None = None
        try:
            # 1. Query understanding (LLM or fallback).
            if features.llm_qu:
                try:
                    structured = await self._qu.understand(query)
                except Exception as exc:
                    log.warning("qu_primary_failed", error=str(exc))
                    structured = await self._qu_fallback.understand(query)
            else:
                structured = await self._qu_fallback.understand(query)
            assert structured is not None  # for type checkers

            if features.vector_only:
                structured = structured.model_copy(update={"vector_only": True})

            # 1.5 Tag filter -> resolve allowed ids from Redis (intersection semantics).
            if query.filters.tags and query.user_id and self._tag_service is not None:
                allowed = await self._tag_service.company_ids_for_tags(query.user_id, query.filters.tags)
                if not allowed:
                    # No matches for the chosen tags.
                    total_ms = int((perf_counter() - started) * 1000)
                    log.info(
                        "search_request",
                        outcome="success",
                        http_status=200,
                        **_search_log_fields(
                            query,
                            features,
                            structured,
                            total_hits=0,
                            took_ms=total_ms,
                            indices_queried=[],
                            semantic_vector_used=False,
                            es_took_ms=0,
                        ),
                    )
                    if self._search_metrics is not None:
                        self._search_metrics.record(
                            outcome="success",
                            llm=features.llm_qu,
                            semantic_on=False,
                            vector_used=False,
                            duration_seconds=(perf_counter() - started),
                        )
                    return SearchResponse(
                        query=query,
                        structured=structured.model_copy(update={"allowed_ids": []}),
                        total=0,
                        page=query.page,
                        page_size=query.page_size,
                        took_ms=total_ms,
                        indices_queried=[],
                        results=[],
                        facets=Facets(),
                        debug={"used_llm": features.llm_qu, "used_semantic": False, "es_query": {"body": {"filter": "tags_no_match"}}},
                    )
                # Cap to avoid gigantic ids filters.
                if len(allowed) > 10_000:
                    allowed = allowed[:10_000]
                structured = structured.model_copy(update={"allowed_ids": allowed})

            # 2. Query vector (optional, for hybrid retrieval / rerank).
            # Coerce in case query-understanding ever yields a non-string (LLM/merge bugs).
            _it = structured.intent_text
            intent = "" if _it is None else str(_it).strip()
            # Semantic fusion only makes sense for relevance sorting. If the user sorts by a field
            # (size/name/founded), we let Elasticsearch do a pure field sort.
            semantic_allowed = query.sort_by == SortField.RELEVANCE
            if features.semantic and semantic_allowed and self._embedder and intent:
                try:
                    query_vector = await self._embedder.embed_query(intent)
                except EmbedderUnavailable as exc:
                    log.warning("embedder_unavailable", error=str(exc))

            # 3. Retrieve.
            engine_result = await self._engine.search(
                structured,
                page=query.page,
                page_size=query.page_size,
                sort_by=query.sort_by.value,
                sort_order=query.sort_order.value,
                query_vector=query_vector,
            )

            # 4. Rerank (safety-net; typically a no-op because ES did RRF).
            ranked_hits = self._reranker.rerank(engine_result.hits, query_vector)

            # 5. Shape + enrich with user tags.
            results = [self._to_result(h) for h in ranked_hits]
            if self._tags is not None and query.user_id:
                results = await self._tags.enrich(query.user_id, results)

            total_ms = int((perf_counter() - started) * 1000)
            duration_s = (perf_counter() - started)
            log.info(
                "search_request",
                outcome="success",
                http_status=200,
                **_search_log_fields(
                    query,
                    features,
                    structured,
                    total_hits=engine_result.total,
                    took_ms=total_ms,
                    indices_queried=engine_result.indices_queried,
                    semantic_vector_used=query_vector is not None,
                    es_took_ms=engine_result.took_ms,
                ),
            )
            if self._search_metrics is not None:
                self._search_metrics.record(
                    outcome="success",
                    llm=features.llm_qu,
                    semantic_on=features.semantic,
                    vector_used=query_vector is not None,
                    duration_seconds=duration_s,
                )

            return SearchResponse(
                query=query,
                structured=structured,
                total=engine_result.total,
                page=query.page,
                page_size=query.page_size,
                took_ms=total_ms,
                indices_queried=engine_result.indices_queried,
                results=results,
                facets=engine_result.facets,
                debug={
                    "es_took_ms": engine_result.took_ms,
                    "tiers_targeted": [self._tier_of(idx) for idx in engine_result.indices_queried],
                    "used_llm": features.llm_qu,
                    "used_semantic": query_vector is not None,
                    "es_query": {
                        "indices": engine_result.indices_queried,
                        "body": engine_result.es_query,
                    },
                },
            )
        except Exception as exc:  # noqa: BLE001 — log + re-raise; handlers map to HTTP
            duration_s = (perf_counter() - started)
            if structured is None:
                try:
                    structured = StructuredQuery.from_filters(query.q, query.filters)
                except Exception:  # noqa: BLE001
                    structured = None
            if self._search_metrics is not None:
                self._search_metrics.record(
                    outcome="error",
                    llm=features.llm_qu,
                    semantic_on=features.semantic,
                    vector_used=query_vector is not None,
                    duration_seconds=duration_s,
                )
            err_fields = _search_log_fields(
                query,
                features,
                structured,
                total_hits=None,
                took_ms=None,
                indices_queried=None,
                semantic_vector_used=query_vector is not None,
                es_took_ms=None,
            )
            log.error(
                "search_request",
                outcome="error",
                error_type=type(exc).__name__,
                error_message=str(exc)[:500],
                **err_fields,
            )
            raise

    @staticmethod
    def _tier_of(index_or_alias: str) -> str:
        tail = index_or_alias.rsplit("_", 1)[-1]
        try:
            TierCountry(tail)
            return tail
        except ValueError:
            return "all"

    @staticmethod
    def _to_result(hit: dict[str, Any]) -> CompanyResult:
        loc_raw = hit.get("locality") or {}
        return CompanyResult(
            id=str(hit.get("_id") or hit.get("source_id") or ""),
            name=hit.get("name") or "",
            domain=hit.get("domain"),
            industry=hit.get("industry"),
            size_range=hit.get("size_range"),
            year_founded=hit.get("year_founded"),
            locality=Locality(
                city=loc_raw.get("city"),
                region=loc_raw.get("region"),
                country_text=loc_raw.get("country_text"),
            ),
            country=hit.get("country") or "row",
            linkedin_url=hit.get("linkedin_url"),
            current_employee_estimate=hit.get("current_employee_estimate"),
            total_employee_estimate=hit.get("total_employee_estimate"),
            score=float(hit.get("_score") or 0.0),
            tags=[],
        )


class TagEnricher:
    """Protocol-ish shim so tests can stub enrichment without importing the tag service."""

    async def enrich(self, user_id: str, results: list[CompanyResult]) -> list[CompanyResult]:  # pragma: no cover - interface
        raise NotImplementedError
