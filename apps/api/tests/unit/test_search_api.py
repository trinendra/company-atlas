"""Endpoint-level tests with deps overridden.

We stub the pipeline entirely so these tests exercise routing,
query parameter parsing, and response shape.
"""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from company_atlas_api.core.pipeline_factory import build_pipeline
from company_atlas_api.domain.models import (
    Facets,
    FilterParams,
    Locality,
    SearchQuery,
    SearchResponse,
    StructuredQuery,
)
from company_atlas_api.main import create_app


class StubPipeline:
    def __init__(self) -> None:
        self.calls: list[Any] = []

    async def run(self, query: SearchQuery, features):
        self.calls.append((query, features))
        return SearchResponse(
            query=query,
            structured=StructuredQuery.from_filters(query.q, query.filters),
            total=1,
            page=query.page,
            page_size=query.page_size,
            took_ms=1,
            indices_queried=["companies_all"],
            results=[],
            facets=Facets(),
            debug={},
        )


def _client_with_stub_pipeline():
    app = create_app()
    stub = StubPipeline()
    app.dependency_overrides[build_pipeline] = lambda: stub
    return TestClient(app), stub


def test_search_get_parses_filters():
    client, stub = _client_with_stub_pipeline()
    r = client.get(
        "/search",
        params={
            "q": "tech",
            "industry": ["software", "technology"],
            "country": ["us"],
            "size": ["10001+"],
            "tags": ["priority", "targets"],
            "page": 2,
            "page_size": 10,
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert body["page"] == 2
    assert body["page_size"] == 10
    query, _features = stub.calls[0]
    assert query.filters.industries == ["software", "technology"]
    assert query.filters.countries == ["us"]
    assert query.filters.tags == ["priority", "targets"]


def test_search_post_accepts_json_body():
    client, _ = _client_with_stub_pipeline()
    r = client.post(
        "/search",
        json={"q": "fintech", "filters": {"countries": ["gb"]}, "page": 1, "page_size": 5},
    )
    assert r.status_code == 200
    assert r.json()["query"]["q"] == "fintech"


def test_filter_params_normalizes_tags():
    f = FilterParams(tags=["  VIP ", "Partner", "  ", ""])
    assert f.tags == ["vip", "partner"]


def test_healthz_ok():
    app = create_app()
    client = TestClient(app)
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}
