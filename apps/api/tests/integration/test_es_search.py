"""Integration test: spin up real Elasticsearch via testcontainers,
bootstrap templates, index a handful of docs, and run the pipeline
end-to-end against the real engine.

Skipped unless `-m integration` is passed and Docker is available.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from elasticsearch import AsyncElasticsearch

from company_atlas_api.core.settings import Settings
from company_atlas_api.domain.models import FilterParams, SearchQuery
from company_atlas_api.search.elasticsearch_bootstrap import ElasticsearchBootstrapper
from company_atlas_api.search.engine.elasticsearch_engine import ElasticsearchEngine
from company_atlas_api.search.engine.index_resolver import IndexResolver
from company_atlas_api.search.pipeline import PipelineFeatures, SearchPipeline
from company_atlas_api.search.query.base import PassthroughQueryUnderstanding
from company_atlas_api.search.ranking.base import IdentityReranker

pytestmark = pytest.mark.integration

try:
    from testcontainers.elasticsearch import ElasticSearchContainer
except Exception:  # pragma: no cover - optional dep
    ElasticSearchContainer = None  # type: ignore[assignment,misc]


@pytest.fixture(scope="module")
def es_container():
    if ElasticSearchContainer is None:
        pytest.skip("testcontainers[elasticsearch] not installed")
    container = ElasticSearchContainer("docker.elastic.co/elasticsearch/elasticsearch:8.13.4")
    container.with_env("xpack.security.enabled", "false")
    container.with_env("discovery.type", "single-node")
    with container:
        yield container.get_url()


@pytest.fixture
async def es(es_container):
    client = AsyncElasticsearch(hosts=[es_container], request_timeout=30)
    yield client
    await client.close()


async def _bootstrap_and_seed(es: AsyncElasticsearch, infra_dir: Path) -> None:
    settings = Settings(es_hosts=",".join([str(es.transport.hosts[0])]))  # type: ignore[attr-defined]
    settings = Settings(es_index_prefix="companies")
    await ElasticsearchBootstrapper(es, settings, infra_dir=infra_dir).run()

    docs = [
        {"_index": "companies_us", "_id": "1", "source_id": "1", "name": "acme", "industry": "software",
         "country": "us", "size_range": "10001+", "year_founded": 2001,
         "locality": {"city": "san francisco", "region": "california", "country_text": "united states"},
         "current_employee_estimate": 50_000, "total_employee_estimate": 80_000},
        {"_index": "companies_us", "_id": "2", "source_id": "2", "name": "contoso tech",
         "industry": "information technology and services", "country": "us", "size_range": "1001-5000",
         "year_founded": 1995,
         "locality": {"city": "los angeles", "region": "california", "country_text": "united states"},
         "current_employee_estimate": 3000, "total_employee_estimate": 4000},
    ]
    from elasticsearch.helpers import async_bulk
    await async_bulk(es, docs, refresh="wait_for")


async def test_search_returns_expected_hits(es):
    repo_root = Path(__file__).resolve().parents[4]
    await _bootstrap_and_seed(es, repo_root / "infra" / "elasticsearch")

    settings = Settings(es_index_prefix="companies")
    pipeline = SearchPipeline(
        query_understanding=PassthroughQueryUnderstanding(),
        fallback_query_understanding=PassthroughQueryUnderstanding(),
        engine=ElasticsearchEngine(es, IndexResolver(settings)),
        reranker=IdentityReranker(),
        embedder=None,
        tag_enricher=None,
    )
    resp = await pipeline.run(
        SearchQuery(q="tech", filters=FilterParams(countries=["us"])),
        PipelineFeatures(llm_qu=False, semantic=False),
    )
    assert resp.total >= 1
    assert any("contoso" in r.name for r in resp.results)
