"""Tags + shared-lists endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Body, Depends, Path
from pydantic import BaseModel, Field

from company_atlas_api.core.deps import get_request_user_id
from company_atlas_api.core.pipeline_factory import build_tag_service
from company_atlas_api.tagging.models import SharedList, Tag
from company_atlas_api.tagging.service import TagService

router = APIRouter(tags=["tags"])


class AddTagRequest(BaseModel):
    tag: str = Field(min_length=1, max_length=64)
    company_ids: list[str] = Field(min_length=1)


class RemoveTagRequest(BaseModel):
    company_ids: list[str] | None = None


class CreateSharedListRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    tag: str = Field(min_length=1, max_length=64)


@router.get("/me/tags", response_model=list[Tag])
async def list_my_tags(
    user_id: Annotated[str, Depends(get_request_user_id)],
    svc: Annotated[TagService, Depends(build_tag_service)],
) -> list[Tag]:
    return await svc.list_tags(user_id)


@router.post("/me/tags", response_model=Tag)
async def add_tag(
    body: Annotated[AddTagRequest, Body(...)],
    user_id: Annotated[str, Depends(get_request_user_id)],
    svc: Annotated[TagService, Depends(build_tag_service)],
) -> Tag:
    return await svc.add_tag(user_id, body.tag, body.company_ids)


@router.delete("/me/tags/{tag}")
async def remove_tag(
    tag: Annotated[str, Path(min_length=1, max_length=64)],
    user_id: Annotated[str, Depends(get_request_user_id)],
    svc: Annotated[TagService, Depends(build_tag_service)],
    body: Annotated[RemoveTagRequest | None, Body()] = None,
) -> dict[str, str]:
    company_ids = body.company_ids if body else None
    await svc.remove_tag(user_id, tag, company_ids)
    return {"status": "ok"}


@router.get("/lists/shared", response_model=list[SharedList])
async def list_shared(svc: Annotated[TagService, Depends(build_tag_service)]) -> list[SharedList]:
    return await svc.list_shared_lists()


@router.post("/lists/shared", response_model=SharedList)
async def create_shared_list(
    body: Annotated[CreateSharedListRequest, Body(...)],
    user_id: Annotated[str, Depends(get_request_user_id)],
    svc: Annotated[TagService, Depends(build_tag_service)],
) -> SharedList:
    return await svc.create_shared_list(user_id, body.name, body.tag)


@router.post("/lists/shared/{list_id}/join", response_model=SharedList)
async def join_shared_list(
    list_id: Annotated[str, Path(min_length=1)],
    user_id: Annotated[str, Depends(get_request_user_id)],
    svc: Annotated[TagService, Depends(build_tag_service)],
) -> SharedList:
    return await svc.join_shared_list(list_id, user_id)
