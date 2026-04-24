"""Pydantic models used across the API.

Principles:
- Input models (`SearchQuery`, `FilterParams`) validate and normalize.
- Storage models (`CompanyDoc`) mirror the Elasticsearch mapping exactly.
- Output models (`CompanyResult`, `SearchResponse`) shape the public API
  response and are what we guarantee via OpenAPI.
"""

from __future__ import annotations

from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from company_atlas_api.domain.enums import SizeBucket, SortField, SortOrder

StrList = Annotated[list[str], Field(default_factory=list)]


class Locality(BaseModel):
    city: str | None = None
    region: str | None = None
    country_text: str | None = None


class CompanyDoc(BaseModel):
    """Storage shape (Elasticsearch document)."""

    model_config = ConfigDict(extra="ignore")

    source_id: str
    name: str
    domain: str | None = None
    industry: str | None = None
    size_range: str | None = None
    year_founded: int | None = None
    locality: Locality = Field(default_factory=Locality)
    country: str
    linkedin_url: str | None = None
    current_employee_estimate: int | None = None
    total_employee_estimate: int | None = None
    embedding: list[float] | None = None
    ingested_at: str | None = None


class FilterParams(BaseModel):
    """Structured filter inputs from the UI."""

    model_config = ConfigDict(extra="forbid")

    industries: StrList
    size_ranges: list[SizeBucket] = Field(default_factory=list)
    countries: StrList
    city: str | None = None
    founded_from: int | None = Field(default=None, ge=1500, le=2100)
    founded_to: int | None = Field(default=None, ge=1500, le=2100)
    employees_min: int | None = Field(default=None, ge=0)
    employees_max: int | None = Field(default=None, ge=0)
    tags: StrList

    @field_validator("countries", mode="after")
    @classmethod
    def _normalize_countries(cls, v: list[str]) -> list[str]:
        return [c.lower().strip() for c in v if c]

    @field_validator("tags", mode="after")
    @classmethod
    def _normalize_tags(cls, v: list[str]) -> list[str]:
        return [t.lower().strip() for t in v if t and str(t).strip()]


class SearchQuery(BaseModel):
    """Top-level request body for POST /search (and the query string for GET)."""

    model_config = ConfigDict(extra="forbid")

    q: str | None = Field(default=None, description="Free-text query.")
    filters: FilterParams = Field(default_factory=FilterParams)
    page: int = Field(default=1, ge=1, le=1000)
    page_size: int = Field(default=20, ge=1, le=100)
    sort_by: SortField = SortField.RELEVANCE
    sort_order: SortOrder = SortOrder.DESC
    user_id: str | None = Field(default=None, description="Optional user identifier for tag enrichment.")


class StructuredQuery(BaseModel):
    """Canonical shape produced by the query-understanding stage.

    This is the only payload the search engine sees. It is either:
      - built directly from UI inputs, or
      - produced by the LLM query-understanding step, or
      - built by the synonym expander fallback.
    """

    model_config = ConfigDict(extra="forbid")

    intent_text: str | None = None
    industries: StrList
    size_ranges: list[SizeBucket] = Field(default_factory=list)
    countries: StrList
    city: str | None = None
    region: str | None = None
    founded_from: int | None = None
    founded_to: int | None = None
    employees_min: int | None = None
    employees_max: int | None = None
    tags: StrList
    # Internal-only: resolved company ids for tag filtering. Populated by the pipeline.
    allowed_ids: StrList
    # Internal-only: when true, disable lexical clauses and use vector retrieval only (plus filters).
    vector_only: bool = False
    expanded_terms: StrList

    @classmethod
    def from_filters(cls, q: str | None, f: FilterParams) -> StructuredQuery:
        return cls(
            intent_text=q,
            industries=list(f.industries),
            size_ranges=list(f.size_ranges),
            countries=list(f.countries),
            city=f.city,
            founded_from=f.founded_from,
            founded_to=f.founded_to,
            employees_min=f.employees_min,
            employees_max=f.employees_max,
            tags=list(f.tags),
            allowed_ids=[],
            vector_only=False,
        )


class CompanyResult(BaseModel):
    """Public result shape returned by /search."""

    id: str
    name: str
    domain: str | None = None
    industry: str | None = None
    size_range: str | None = None
    year_founded: int | None = None
    locality: Locality = Field(default_factory=Locality)
    country: str
    linkedin_url: str | None = None
    current_employee_estimate: int | None = None
    total_employee_estimate: int | None = None
    score: float
    tags: StrList


class FacetBucket(BaseModel):
    value: str
    count: int


class Facets(BaseModel):
    industries: list[FacetBucket] = Field(default_factory=list)
    countries: list[FacetBucket] = Field(default_factory=list)
    size_ranges: list[FacetBucket] = Field(default_factory=list)


class SearchResponse(BaseModel):
    query: SearchQuery
    structured: StructuredQuery
    total: int
    page: int
    page_size: int
    took_ms: int
    indices_queried: StrList
    results: list[CompanyResult] = Field(default_factory=list)
    facets: Facets = Field(default_factory=Facets)
    debug: dict[str, Any] = Field(default_factory=dict)
