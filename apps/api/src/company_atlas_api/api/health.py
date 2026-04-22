"""Health endpoints: liveness (`/healthz`) + readiness (`/readyz`)."""

from __future__ import annotations

from typing import Annotated

from elasticsearch import AsyncElasticsearch
from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from redis.asyncio import Redis

from company_atlas_api.core.deps import get_es, get_redis

router = APIRouter(tags=["health"])


@router.get("/healthz", summary="Liveness probe")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/readyz", summary="Readiness probe")
async def readyz(
    es: Annotated[AsyncElasticsearch, Depends(get_es)],
    redis: Annotated[Redis, Depends(get_redis)],
) -> JSONResponse:
    checks: dict[str, str] = {}
    overall_ok = True

    try:
        info = await es.cluster.health(request_timeout=2)
        checks["elasticsearch"] = info.get("status", "unknown")
    except Exception as exc:
        overall_ok = False
        checks["elasticsearch"] = f"error: {type(exc).__name__}"

    try:
        pong = await redis.ping()
        checks["redis"] = "ok" if pong else "pong_missing"
    except Exception as exc:
        overall_ok = False
        checks["redis"] = f"error: {type(exc).__name__}"

    return JSONResponse(
        status_code=status.HTTP_200_OK if overall_ok else status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"status": "ok" if overall_ok else "degraded", "checks": checks},
    )
