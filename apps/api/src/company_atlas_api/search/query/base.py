"""Query-understanding interface + no-op and chained implementations."""

from __future__ import annotations

from abc import ABC, abstractmethod

from company_atlas_api.core.logging import get_logger
from company_atlas_api.domain.models import SearchQuery, StructuredQuery
from company_atlas_api.search.query.synonyms import SynonymExpander

log = get_logger(__name__)


class QueryUnderstanding(ABC):
    """Transform a raw `SearchQuery` into a canonical `StructuredQuery`.

    Implementations must be pure (no side effects other than caching).
    They may enrich the input query with inferred filters, expanded
    synonyms, or detected entities, but must never drop explicit user
    filters.
    """

    @abstractmethod
    async def understand(self, query: SearchQuery) -> StructuredQuery: ...


class PassthroughQueryUnderstanding(QueryUnderstanding):
    """Trivial implementation used when LLM is disabled.

    Returns the user's structured inputs verbatim.
    """

    async def understand(self, query: SearchQuery) -> StructuredQuery:
        return StructuredQuery.from_filters(query.q, query.filters)


class DeterministicQueryUnderstanding(QueryUnderstanding):
    """Deterministic query understanding (no LLM).

    Applies `SynonymExpander` to infer industries and locale hints from free text.
    """

    def __init__(self, synonyms: SynonymExpander | None = None) -> None:
        self._synonyms = synonyms or SynonymExpander()

    async def understand(self, query: SearchQuery) -> StructuredQuery:
        base = StructuredQuery.from_filters(query.q, query.filters)
        return self._synonyms.expand(base, query.q)


class ChainedQueryUnderstanding(QueryUnderstanding):
    """Try each implementation in order; stop at the first that returns without error.

    This is how we compose "LLM first, deterministic fallback".
    """

    def __init__(self, chain: list[QueryUnderstanding]) -> None:
        if not chain:
            raise ValueError("Chain must not be empty")
        self._chain = chain

    async def understand(self, query: SearchQuery) -> StructuredQuery:
        last_error: Exception | None = None
        for stage in self._chain:
            try:
                return await stage.understand(query)
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                log.warning("qu_stage_failed", stage=type(stage).__name__, error=str(exc))
        assert last_error is not None
        raise last_error
