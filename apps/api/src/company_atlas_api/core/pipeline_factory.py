"""Wires up `SearchPipeline` from shared dependencies.

Single place that knows how the graph is composed, so routers don't
have to import every implementation.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Annotated

import httpx
from elasticsearch import AsyncElasticsearch
from fastapi import Depends, Request
from redis.asyncio import Redis

from company_atlas_api.core.deps import get_es, get_redis
from company_atlas_api.core.settings import Settings, get_settings
from company_atlas_api.embeddings.client import EmbedderClient
from company_atlas_api.search.engine.elasticsearch_engine import ElasticsearchEngine
from company_atlas_api.search.engine.index_resolver import IndexResolver
from company_atlas_api.core.search_metrics import SearchMetricsRecorder
from company_atlas_api.search.pipeline import SearchPipeline
from company_atlas_api.search.query.base import (
    ChainedQueryUnderstanding,
    DeterministicQueryUnderstanding,
    PassthroughQueryUnderstanding,
    QueryUnderstanding,
)
from company_atlas_api.search.query.llm import LlmQueryUnderstanding
from company_atlas_api.search.ranking.base import IdentityReranker
from company_atlas_api.tagging.service import RedisTagEnricher, TagService


@lru_cache(maxsize=1)
def _httpx() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=3.0)


def build_embedder(
    settings: Annotated[Settings, Depends(get_settings)],
    redis: Annotated[Redis, Depends(get_redis)],
) -> EmbedderClient:
    return EmbedderClient(base_url=settings.embedder_url, http=_httpx(), redis=redis)


def build_query_understanding(
    settings: Annotated[Settings, Depends(get_settings)],
    redis: Annotated[Redis, Depends(get_redis)],
) -> QueryUnderstanding:
    deterministic = DeterministicQueryUnderstanding()
    if not settings.openai_api_key:
        return deterministic
    from openai import AsyncOpenAI

    openai_client = AsyncOpenAI(api_key=settings.openai_api_key, timeout=settings.llm_timeout_seconds)
    llm = LlmQueryUnderstanding(
        openai_client,
        settings.openai_model,
        redis=redis,
        cache_ttl_seconds=settings.llm_cache_ttl_seconds,
        timeout_seconds=settings.llm_timeout_seconds,
    )
    # LLM first; deterministic fallback if LLM is down/invalid.
    return ChainedQueryUnderstanding([llm, deterministic])


def build_fallback_query_understanding() -> QueryUnderstanding:
    # Deterministic expansion even when LLM is disabled.
    return DeterministicQueryUnderstanding()


def build_tag_service(redis: Annotated[Redis, Depends(get_redis)]) -> TagService:
    return TagService(redis)


def build_pipeline(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    es: Annotated[AsyncElasticsearch, Depends(get_es)],
    qu: Annotated[QueryUnderstanding, Depends(build_query_understanding)],
    fallback: Annotated[QueryUnderstanding, Depends(build_fallback_query_understanding)],
    embedder: Annotated[EmbedderClient, Depends(build_embedder)],
    tag_service: Annotated[TagService, Depends(build_tag_service)],
) -> SearchPipeline:
    resolver = IndexResolver(settings)
    engine = ElasticsearchEngine(es, resolver)
    search_metrics: SearchMetricsRecorder | None = getattr(request.app.state, "search_metrics", None)
    return SearchPipeline(
        query_understanding=qu,
        fallback_query_understanding=fallback,
        engine=engine,
        reranker=IdentityReranker(),
        embedder=embedder,
        tag_enricher=RedisTagEnricher(tag_service),
        tag_service=tag_service,
        search_metrics=search_metrics,
    )
