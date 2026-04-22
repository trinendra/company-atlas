"""Client-side cosine-similarity reranker.

Used when ES-side RRF is disabled or the backend refuses kNN (e.g. a
test cluster or an older Elasticsearch). Expects hits to include an
`embedding` field; hits without one keep their original order.
"""

from __future__ import annotations

import math
from typing import Any

from company_atlas_api.search.ranking.base import Reranker

_FUSION_ALPHA = 0.6  # weight of original BM25 score vs cosine


class LocalCosineReranker(Reranker):
    def rerank(self, hits: list[dict[str, Any]], query_vector: list[float] | None) -> list[dict[str, Any]]:
        if not query_vector or not hits:
            return hits
        qnorm = math.sqrt(sum(v * v for v in query_vector)) or 1.0
        bm25_max = max((h.get("_score") or 0.0) for h in hits) or 1.0

        fused: list[tuple[float, dict[str, Any]]] = []
        for hit in hits:
            emb = hit.get("embedding")
            bm25 = (hit.get("_score") or 0.0) / bm25_max
            if emb and len(emb) == len(query_vector):
                dot = sum(a * b for a, b in zip(emb, query_vector, strict=False))
                dnorm = math.sqrt(sum(v * v for v in emb)) or 1.0
                cos = dot / (qnorm * dnorm)
            else:
                cos = 0.0
            score = _FUSION_ALPHA * bm25 + (1 - _FUSION_ALPHA) * cos
            hit["_score"] = score
            fused.append((score, hit))

        fused.sort(key=lambda t: t[0], reverse=True)
        return [h for _, h in fused]
