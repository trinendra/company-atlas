"""Tagging domain models."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class Tag(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=64)
    count: int = 0


class TagCompanyAssignment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tag: str = Field(min_length=1, max_length=64)
    company_ids: list[str] = Field(min_length=1, max_length=500)


class SharedList(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    owner: str
    name: str
    tag: str
    members: list[str] = Field(default_factory=list)
