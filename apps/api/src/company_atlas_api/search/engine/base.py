"""Search engine interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from company_atlas_api.domain.models import Facets, StructuredQuery


@dataclass(slots=True)
class SearchEngineResult:
    hits: list[dict[str, Any]]
    total: int
    took_ms: int
    indices_queried: list[str]
    facets: Facets = field(default_factory=Facets)
    es_query: dict[str, Any] | None = None


class SearchEngine(ABC):
    """A backend capable of running a `StructuredQuery` and returning hits.

    Implementations own the query DSL. The pipeline stays backend-agnostic.
    """

    @abstractmethod
    async def search(
        self,
        query: StructuredQuery,
        *,
        page: int,
        page_size: int,
        sort_by: str,
        sort_order: str,
        query_vector: list[float] | None,
    ) -> SearchEngineResult: ...
