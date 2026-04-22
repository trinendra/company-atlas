"""Elasticsearch-backed SearchEngine.

Responsibilities:
- Translate a `StructuredQuery` into an ES request body.
- Combine BM25 `multi_match` with optional kNN via Reciprocal Rank Fusion
  (ES 8.8+ `retriever: { rrf: {...} }`) when a query vector is supplied.
- Return facets (term aggregations) so the UI can render filter panels.

The query builder is a separate class so it can be unit-tested without
a live cluster.
"""

from __future__ import annotations

from time import perf_counter
from typing import Any

from elasticsearch import AsyncElasticsearch
from elasticsearch import ApiError as EsApiError

from company_atlas_api.core.errors import UpstreamError
from company_atlas_api.core.logging import get_logger
from company_atlas_api.domain.models import FacetBucket, Facets, StructuredQuery
from company_atlas_api.search.engine.base import SearchEngine, SearchEngineResult
from company_atlas_api.search.engine.index_resolver import IndexResolver
from company_atlas_api.search.engine.query_builder import EsQueryBuilder

log = get_logger(__name__)


def _redact_query(body: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of the ES body safe to include in API responses.

    The kNN query vector is a 384-dim array; dumping it into every response
    inflates the payload by ~8 KB and is useless for humans. We replace it
    with a small placeholder while keeping all other knobs intact.
    """
    import copy

    out = copy.deepcopy(body)
    knn = out.get("knn")
    if isinstance(knn, dict) and isinstance(knn.get("query_vector"), list):
        vec = knn["query_vector"]
        knn["query_vector"] = f"<{len(vec)}-d vector, first3={vec[:3]}>"
    return out


class ElasticsearchEngine(SearchEngine):
    def __init__(
        self,
        client: AsyncElasticsearch,
        index_resolver: IndexResolver,
        query_builder: EsQueryBuilder | None = None,
    ) -> None:
        self._es = client
        self._resolver = index_resolver
        self._builder = query_builder or EsQueryBuilder()

    async def search(
        self,
        query: StructuredQuery,
        *,
        page: int,
        page_size: int,
        sort_by: str,
        sort_order: str,
        query_vector: list[float] | None,
    ) -> SearchEngineResult:
        indices = self._resolver.resolve(query.countries)
        body = self._builder.build(
            query,
            page=page,
            page_size=page_size,
            sort_by=sort_by,
            sort_order=sort_order,
            query_vector=query_vector,
            use_rrf=True,
        )
        started = perf_counter()
        try:
            resp = await self._es.search(index=",".join(indices), **body)
            took_ms = int((perf_counter() - started) * 1000)
            hits = [self._shape_hit(h) for h in resp.get("hits", {}).get("hits", [])]
            total_obj = resp.get("hits", {}).get("total", {})
            total = total_obj.get("value", 0) if isinstance(total_obj, dict) else int(total_obj or 0)
            facets = self._extract_facets(resp.get("aggregations", {}) or {})
            return SearchEngineResult(
                hits=hits,
                total=total,
                took_ms=took_ms,
                indices_queried=indices,
                facets=facets,
                es_query=_redact_query(body),
            )
        except EsApiError as exc:
            # Some Elasticsearch distributions require a paid license for ES-side RRF.
            # If blocked, we fall back to client-side fusion: run BM25 + kNN separately and RRF locally.
            if _is_rrf_license_error(exc) and query_vector is not None:
                log.warning("es_rrf_blocked_fallback_to_client_rrf", indices=indices, error=str(exc))
                return await self._search_client_rrf(
                    query,
                    indices=indices,
                    page=page,
                    page_size=page_size,
                    sort_by=sort_by,
                    sort_order=sort_order,
                    query_vector=query_vector,
                )
            log.warning("es_search_failed", indices=indices, error=str(exc))
            raise UpstreamError("elasticsearch search failed", details={"error": str(exc)}) from exc

    async def _search_client_rrf(
        self,
        query: StructuredQuery,
        *,
        indices: list[str],
        page: int,
        page_size: int,
        sort_by: str,
        sort_order: str,
        query_vector: list[float],
    ) -> SearchEngineResult:
        # 1) BM25-only search (facets come from here).
        bm25_body = self._builder.build(
            query,
            page=page,
            page_size=page_size,
            sort_by=sort_by,
            sort_order=sort_order,
            query_vector=None,
        )
        # 2) kNN search without ES-side RRF.
        knn_body = self._builder.build(
            query,
            page=page,
            page_size=page_size,
            sort_by=sort_by,
            sort_order=sort_order,
            query_vector=query_vector,
            use_rrf=False,
        )
        # Remove sort for pure knn retrieval; let similarity score drive rank.
        knn_body.pop("sort", None)

        started = perf_counter()
        bm25_resp = await self._es.search(index=",".join(indices), **bm25_body)
        knn_resp = await self._es.search(index=",".join(indices), **knn_body)
        took_ms = int((perf_counter() - started) * 1000)

        bm25_hits = [self._shape_hit(h) for h in bm25_resp.get("hits", {}).get("hits", [])]
        knn_hits = [self._shape_hit(h) for h in knn_resp.get("hits", {}).get("hits", [])]

        # Client-side RRF.
        fused = _rrf_fuse(bm25_hits, knn_hits, rank_constant=60)

        total_obj = bm25_resp.get("hits", {}).get("total", {})
        total = total_obj.get("value", 0) if isinstance(total_obj, dict) else int(total_obj or 0)
        facets = self._extract_facets(bm25_resp.get("aggregations", {}) or {})
        return SearchEngineResult(
            hits=fused[:page_size],
            total=total,
            took_ms=took_ms,
            indices_queried=indices,
            facets=facets,
            es_query={
                "hybrid": "client_rrf",
                "bm25": _redact_query(bm25_body),
                "knn": _redact_query(knn_body),
            },
        )

    @staticmethod
    def _shape_hit(h: dict[str, Any]) -> dict[str, Any]:
        src = h.get("_source") or {}
        src["_id"] = h.get("_id")
        src["_score"] = h.get("_score") or 0.0
        return src

    @staticmethod
    def _extract_facets(aggs: dict[str, Any]) -> Facets:
        def buckets(key: str) -> list[FacetBucket]:
            raw = aggs.get(key, {}).get("buckets", []) if isinstance(aggs.get(key), dict) else []
            return [FacetBucket(value=str(b["key"]), count=int(b["doc_count"])) for b in raw]

        return Facets(
            industries=buckets("industries"),
            countries=buckets("countries"),
            size_ranges=buckets("size_ranges"),
        )


def _is_rrf_license_error(exc: EsApiError) -> bool:
    try:
        msg = str(exc).lower()
        return "rrf" in msg and "license" in msg
    except Exception:  # noqa: BLE001
        return False


def _rrf_fuse(
    bm25_hits: list[dict[str, Any]],
    knn_hits: list[dict[str, Any]],
    *,
    rank_constant: int = 60,
) -> list[dict[str, Any]]:
    # Assign RRF score based on ranks in each list, then return sorted unique docs.
    scores: dict[str, float] = {}
    docs: dict[str, dict[str, Any]] = {}

    def add(hits: list[dict[str, Any]]) -> None:
        for rank, h in enumerate(hits, start=1):
            _id = str(h.get("_id") or "")
            if not _id:
                continue
            docs[_id] = h
            scores[_id] = scores.get(_id, 0.0) + 1.0 / (rank_constant + rank)

    add(bm25_hits)
    add(knn_hits)

    fused = []
    for _id, s in scores.items():
        h = docs[_id]
        h["_score"] = float(s)
        fused.append(h)
    # Deterministic tie-breaks: higher employee estimate, then name, then id.
    fused.sort(
        key=lambda x: (
            -(x.get("_score") or 0.0),
            -(x.get("current_employee_estimate") or 0),
            str(x.get("name") or ""),
            str(x.get("_id") or ""),
        )
    )
    return fused
