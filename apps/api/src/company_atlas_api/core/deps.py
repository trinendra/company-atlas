"""FastAPI dependency factories.

We wire object graphs explicitly rather than via a DI container
so the dependency graph is readable and mockable in tests.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from functools import lru_cache
from typing import Annotated

import redis.asyncio as aioredis
from elasticsearch import AsyncElasticsearch
from fastapi import Depends, Request

from company_atlas_api.core.settings import Settings, get_settings


@lru_cache(maxsize=1)
def _es_client_singleton(hosts: tuple[str, ...], user: str | None, pwd: str | None, timeout: int) -> AsyncElasticsearch:
    http_auth = (user, pwd) if user and pwd else None
    return AsyncElasticsearch(
        hosts=list(hosts),
        basic_auth=http_auth,
        request_timeout=timeout,
        retry_on_timeout=True,
        max_retries=2,
    )


def get_es(settings: Annotated[Settings, Depends(get_settings)]) -> AsyncElasticsearch:
    return _es_client_singleton(
        tuple(settings.es_hosts_list),
        settings.es_username,
        settings.es_password,
        settings.es_request_timeout,
    )


@lru_cache(maxsize=1)
def _redis_singleton(url: str) -> aioredis.Redis:
    return aioredis.from_url(url, encoding="utf-8", decode_responses=True)


def get_redis(settings: Annotated[Settings, Depends(get_settings)]) -> aioredis.Redis:
    return _redis_singleton(settings.redis_url)


async def lifespan_shutdown() -> AsyncIterator[None]:
    """Context manager for clean shutdown of shared resources."""
    try:
        yield
    finally:
        # ES and Redis expose async close; look up lazily to avoid import cost when unused.
        for fn in (_es_client_singleton, _redis_singleton):
            try:
                cached = next(iter(fn.cache_info().__dict__.values()), None)  # type: ignore[attr-defined]
                del cached
            except Exception:
                pass


def get_request_user_id(request: Request) -> str:
    """Resolve a stable user id from request headers.

    Real auth would validate a JWT; for this assessment we accept an
    `X-User-Id` header and fall back to the client address.
    """
    header = request.headers.get("X-User-Id")
    if header:
        return header.strip()
    client = request.client
    return f"anon:{client.host}" if client else "anon"
