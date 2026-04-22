"""Search + facets endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Body, Depends, Header, Query, Request

from company_atlas_api.core.deps import get_request_user_id
from company_atlas_api.core.pipeline_factory import build_pipeline
from company_atlas_api.core.settings import Settings, get_settings
from company_atlas_api.domain.enums import SizeBucket, SortField, SortOrder
from company_atlas_api.domain.models import FilterParams, SearchQuery, SearchResponse
from company_atlas_api.search.pipeline import PipelineFeatures, SearchPipeline

router = APIRouter(tags=["search"])


def _features(settings: Settings, header: str | None) -> PipelineFeatures:
    llm = settings.feature_llm_query_understanding
    semantic = settings.feature_semantic_rerank
    vector_only = False
    if header:
        tokens = {t.strip().lower() for t in header.split(",") if t.strip()}
        llm = "llm" in tokens if "-llm" not in tokens else False
        semantic = "semantic" in tokens if "-semantic" not in tokens else False
        vector_only = "vector-only" in tokens or "vector_only" in tokens
        if "-llm" in tokens:
            llm = False
        if "-semantic" in tokens:
            semantic = False
    if not settings.openai_api_key:
        llm = False
    # vector-only implies semantic must be on.
    if vector_only:
        semantic = True
    return PipelineFeatures(llm_qu=llm, semantic=semantic, vector_only=vector_only)


@router.post(
    "/search",
    response_model=SearchResponse,
    summary="Search companies (JSON body)",
)
async def search_post(
    request: Request,
    body: Annotated[SearchQuery, Body(...)],
    settings: Annotated[Settings, Depends(get_settings)],
    pipeline: Annotated[SearchPipeline, Depends(build_pipeline)],
    user_id: Annotated[str, Depends(get_request_user_id)],
    x_features: Annotated[str | None, Header(alias="X-Features")] = None,
) -> SearchResponse:
    req = body if body.user_id else body.model_copy(update={"user_id": user_id})
    _ = request  # rate limiting handled by SlowAPIMiddleware
    return await pipeline.run(req, _features(settings, x_features))


@router.get(
    "/search",
    response_model=SearchResponse,
    summary="Search companies (query-string)",
)
async def search_get(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    pipeline: Annotated[SearchPipeline, Depends(build_pipeline)],
    user_id: Annotated[str, Depends(get_request_user_id)],
    q: str | None = None,
    industry: Annotated[list[str] | None, Query()] = None,
    size: Annotated[list[SizeBucket] | None, Query()] = None,
    country: Annotated[list[str] | None, Query()] = None,
    city: str | None = None,
    founded_from: int | None = Query(default=None, ge=1500, le=2100),
    founded_to: int | None = Query(default=None, ge=1500, le=2100),
    employees_min: int | None = Query(default=None, ge=0),
    employees_max: int | None = Query(default=None, ge=0),
    tags: Annotated[list[str] | None, Query()] = None,
    page: int = Query(default=1, ge=1, le=1000),
    page_size: int = Query(default=20, ge=1, le=100),
    sort_by: SortField = SortField.RELEVANCE,
    sort_order: SortOrder = SortOrder.DESC,
    x_features: Annotated[str | None, Header(alias="X-Features")] = None,
) -> SearchResponse:
    filters = FilterParams(
        industries=industry or [],
        size_ranges=size or [],
        countries=country or [],
        city=city,
        founded_from=founded_from,
        founded_to=founded_to,
        employees_min=employees_min,
        employees_max=employees_max,
        tags=tags or [],
    )
    query = SearchQuery(
        q=q,
        filters=filters,
        page=page,
        page_size=page_size,
        sort_by=sort_by,
        sort_order=sort_order,
        user_id=user_id,
    )
    _ = request
    return await pipeline.run(query, _features(settings, x_features))
