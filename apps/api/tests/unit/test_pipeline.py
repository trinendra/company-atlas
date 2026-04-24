"""End-to-end test of SearchPipeline using in-memory fakes.

We stub the SearchEngine, embedder, and query-understanding so the
pipeline's composition logic is exercised without any network I/O.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import pytest

from company_atlas_api.core.errors import UpstreamError
from company_atlas_api.domain.enums import SortField, SortOrder
from company_atlas_api.domain.models import FilterParams, SearchQuery, StructuredQuery
from company_atlas_api.search.engine.base import SearchEngine, SearchEngineResult
from company_atlas_api.search.pipeline import PipelineFeatures, SearchPipeline
from company_atlas_api.search.query.base import PassthroughQueryUnderstanding, QueryUnderstanding
from company_atlas_api.search.ranking.base import IdentityReranker


class FakeEngine(SearchEngine):
    def __init__(self, hits: list[dict[str, Any]]):
        self._hits = hits
        self.last_call: dict[str, Any] = {}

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
        self.last_call = {
            "countries": query.countries,
            "intent_text": query.intent_text,
            "query_vector": query_vector,
            "allowed_ids": list(query.allowed_ids),
        }
        return SearchEngineResult(
            hits=self._hits,
            total=len(self._hits),
            took_ms=1,
            indices_queried=["companies_us"],
        )


class FailingQU(QueryUnderstanding):
    async def understand(self, query):
        raise UpstreamError("boom")


class StubEmbedder:
    async def embed_query(self, text: str) -> list[float]:
        return [0.1, 0.2, 0.3]


class FakeTagService:
    def __init__(self, company_ids: list[str] | None, *, no_match: bool = False) -> None:
        self._company_ids = company_ids
        self._no_match = no_match

    async def company_ids_for_tags(self, user_id: str, tags: Iterable[str]) -> list[str]:
        if self._no_match:
            return []
        if self._company_ids is not None:
            return list(self._company_ids)
        return ["c1", "c2"]


@pytest.fixture
def sample_hits() -> list[dict[str, Any]]:
    return [
        {
            "_id": "c1",
            "_score": 1.2,
            "source_id": "c1",
            "name": "acme",
            "industry": "technology",
            "country": "us",
            "locality": {"city": "san francisco", "region": "california", "country_text": "united states"},
        },
    ]


async def test_pipeline_uses_fallback_when_llm_disabled(sample_hits):
    engine = FakeEngine(sample_hits)
    pipeline = SearchPipeline(
        query_understanding=PassthroughQueryUnderstanding(),
        fallback_query_understanding=PassthroughQueryUnderstanding(),
        engine=engine,
        reranker=IdentityReranker(),
        embedder=None,
        tag_enricher=None,
    )
    query = SearchQuery(
        q="tech companies",
        filters=FilterParams(countries=["us"]),
        sort_by=SortField.RELEVANCE,
        sort_order=SortOrder.DESC,
    )
    resp = await pipeline.run(query, PipelineFeatures(llm_qu=False, semantic=False))
    assert resp.total == 1
    assert resp.results[0].name == "acme"
    assert engine.last_call["query_vector"] is None


async def test_pipeline_falls_back_when_primary_qu_fails(sample_hits):
    engine = FakeEngine(sample_hits)
    pipeline = SearchPipeline(
        query_understanding=FailingQU(),
        fallback_query_understanding=PassthroughQueryUnderstanding(),
        engine=engine,
        reranker=IdentityReranker(),
        embedder=None,
        tag_enricher=None,
    )
    query = SearchQuery(q="anything", filters=FilterParams())
    resp = await pipeline.run(query, PipelineFeatures(llm_qu=True, semantic=False))
    assert resp.total == 1


async def test_pipeline_embeds_query_when_semantic_enabled(sample_hits):
    engine = FakeEngine(sample_hits)
    pipeline = SearchPipeline(
        query_understanding=PassthroughQueryUnderstanding(),
        fallback_query_understanding=PassthroughQueryUnderstanding(),
        engine=engine,
        reranker=IdentityReranker(),
        embedder=StubEmbedder(),  # type: ignore[arg-type]
        tag_enricher=None,
    )
    query = SearchQuery(q="software", filters=FilterParams())
    await pipeline.run(query, PipelineFeatures(llm_qu=False, semantic=True))
    assert engine.last_call["query_vector"] == [0.1, 0.2, 0.3]


async def test_pipeline_skips_embed_when_intent_is_whitespace_only(sample_hits):
    call_count: dict[str, int] = {"n": 0}

    class CountingStub:
        async def embed_query(self, _text: str) -> list[float]:  # noqa: ANN201
            call_count["n"] += 1
            return [0.1]

    engine = FakeEngine(sample_hits)
    pipeline = SearchPipeline(
        query_understanding=PassthroughQueryUnderstanding(),
        fallback_query_understanding=PassthroughQueryUnderstanding(),
        engine=engine,
        reranker=IdentityReranker(),
        embedder=CountingStub(),  # type: ignore[arg-type]
        tag_enricher=None,
    )
    query = SearchQuery(q="   \t  ", filters=FilterParams())
    await pipeline.run(query, PipelineFeatures(llm_qu=False, semantic=True))
    assert call_count["n"] == 0
    assert engine.last_call["query_vector"] is None


async def test_pipeline_skips_semantic_when_sort_is_not_relevance(sample_hits):
    call_count: dict[str, int] = {"n": 0}

    class CountingStub:
        async def embed_query(self, _text: str) -> list[float]:  # noqa: ANN201
            call_count["n"] += 1
            return [0.1, 0.2, 0.3]

    engine = FakeEngine(sample_hits)
    pipeline = SearchPipeline(
        query_understanding=PassthroughQueryUnderstanding(),
        fallback_query_understanding=PassthroughQueryUnderstanding(),
        engine=engine,
        reranker=IdentityReranker(),
        embedder=CountingStub(),  # type: ignore[arg-type]
        tag_enricher=None,
    )
    query = SearchQuery(q="software", filters=FilterParams(), sort_by=SortField.SIZE, sort_order=SortOrder.DESC)
    await pipeline.run(query, PipelineFeatures(llm_qu=False, semantic=True))
    assert call_count["n"] == 0
    assert engine.last_call["query_vector"] is None


async def test_pipeline_resolves_tag_filter_to_allowed_ids(sample_hits):
    engine = FakeEngine(sample_hits)
    tag_svc = FakeTagService(["a", "b"])
    pipeline = SearchPipeline(
        query_understanding=PassthroughQueryUnderstanding(),
        fallback_query_understanding=PassthroughQueryUnderstanding(),
        engine=engine,
        reranker=IdentityReranker(),
        embedder=None,
        tag_enricher=None,
        tag_service=tag_svc,
    )
    query = SearchQuery(
        q="tech",
        filters=FilterParams(countries=["us"], tags=["priority"]),
        user_id="alice",
    )
    await pipeline.run(query, PipelineFeatures(llm_qu=False, semantic=False))
    assert engine.last_call["allowed_ids"] == ["a", "b"]


async def test_pipeline_tag_filter_no_match_skips_search(sample_hits):
    engine = FakeEngine(sample_hits)
    tag_svc = FakeTagService(None, no_match=True)
    pipeline = SearchPipeline(
        query_understanding=PassthroughQueryUnderstanding(),
        fallback_query_understanding=PassthroughQueryUnderstanding(),
        engine=engine,
        reranker=IdentityReranker(),
        embedder=None,
        tag_enricher=None,
        tag_service=tag_svc,
    )
    query = SearchQuery(
        q="tech",
        filters=FilterParams(countries=["us"], tags=["missing"]),
        user_id="alice",
    )
    resp = await pipeline.run(query, PipelineFeatures(llm_qu=False, semantic=False))
    assert resp.total == 0
    assert engine.last_call == {}
