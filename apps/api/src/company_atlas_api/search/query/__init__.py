"""Query-understanding stage.

Public objects:
- `QueryUnderstanding`  (interface)
- `PassthroughQueryUnderstanding`  (no-op; UI-driven filters)
- `LlmQueryUnderstanding`            (OpenAI gpt-4o-mini, Redis-cached)
- `ChainedQueryUnderstanding`        (try LLM; fall back)
- `SynonymExpander`                  (deterministic industry/location expansion)
"""

from company_atlas_api.search.query.base import (
    ChainedQueryUnderstanding,
    DeterministicQueryUnderstanding,
    PassthroughQueryUnderstanding,
    QueryUnderstanding,
)
from company_atlas_api.search.query.llm import LlmQueryUnderstanding
from company_atlas_api.search.query.synonyms import SynonymExpander

__all__ = [
    "ChainedQueryUnderstanding",
    "DeterministicQueryUnderstanding",
    "LlmQueryUnderstanding",
    "PassthroughQueryUnderstanding",
    "QueryUnderstanding",
    "SynonymExpander",
]
