"""Result ranking stage.

`Reranker` is the abstract interface. `IdentityReranker` is the no-op.
`LocalCosineReranker` boosts documents whose stored embedding is
close to the query vector; it is only used as a safety net if the
ES-side RRF is disabled (e.g. in tests or on older clusters).
"""

from company_atlas_api.search.ranking.base import IdentityReranker, Reranker
from company_atlas_api.search.ranking.local_cosine import LocalCosineReranker

__all__ = ["IdentityReranker", "LocalCosineReranker", "Reranker"]
