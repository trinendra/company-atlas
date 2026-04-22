"""LlmQueryUnderstanding with a stubbed OpenAI client and fake redis."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from fakeredis import aioredis

from company_atlas_api.domain.models import FilterParams, SearchQuery
from company_atlas_api.search.query.llm import LlmQueryUnderstanding


class StubOpenAI:
    def __init__(self, payload: dict):
        self.payload = payload
        self.calls = 0

        async def _create(**kwargs):
            self.calls += 1
            content = json.dumps(payload)
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])

        self.chat = SimpleNamespace(completions=SimpleNamespace(create=_create))


@pytest.fixture
async def redis_client():
    r = aioredis.FakeRedis(decode_responses=True)
    yield r
    await r.aclose()


async def test_llm_merges_without_dropping_user_filters(redis_client):
    stub = StubOpenAI(
        payload={
            "intent_text": "tech companies",
            "industries": ["software", "information technology and services"],
            "countries": ["us"],
            "region": "california",
            "city": None,
            "founded_from": None,
            "founded_to": None,
            "employees_min": None,
            "employees_max": None,
        }
    )
    qu = LlmQueryUnderstanding(stub, "gpt-4o-mini", redis=redis_client)
    query = SearchQuery(
        q="tech companies in california",
        filters=FilterParams(industries=["fintech"], countries=["in"]),
    )
    out = await qu.understand(query)

    assert "fintech" in out.industries
    assert "software" in out.industries
    assert set(out.countries) >= {"in", "us"}
    assert out.region == "california"
    assert stub.calls == 1


async def test_llm_cache_hit_avoids_second_call(redis_client):
    stub = StubOpenAI(payload={
        "intent_text": "tech", "industries": ["technology"],
        "countries": [], "region": None, "city": None,
        "founded_from": None, "founded_to": None,
        "employees_min": None, "employees_max": None,
    })
    qu = LlmQueryUnderstanding(stub, "gpt-4o-mini", redis=redis_client)
    q = SearchQuery(q="tech companies")
    await qu.understand(q)
    await qu.understand(q)
    assert stub.calls == 1
