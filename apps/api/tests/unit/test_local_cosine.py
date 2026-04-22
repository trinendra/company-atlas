from company_atlas_api.search.ranking.local_cosine import LocalCosineReranker


def test_reranker_prefers_closer_vector():
    hits = [
        {"_id": "a", "_score": 1.0, "embedding": [1.0, 0.0, 0.0]},
        {"_id": "b", "_score": 1.0, "embedding": [0.0, 1.0, 0.0]},
        {"_id": "c", "_score": 1.0, "embedding": [0.9, 0.0, 0.0]},
    ]
    q = [1.0, 0.0, 0.0]
    out = LocalCosineReranker().rerank(hits, q)
    assert out[0]["_id"] == "a"
    assert out[1]["_id"] == "c"
    assert out[2]["_id"] == "b"


def test_reranker_no_vector_returns_input_unchanged():
    hits = [{"_id": "a", "_score": 1.0}]
    assert LocalCosineReranker().rerank(hits, None) is hits


def test_reranker_ignores_missing_embeddings():
    hits = [
        {"_id": "a", "_score": 2.0},
        {"_id": "b", "_score": 1.0, "embedding": [1.0, 0.0]},
    ]
    out = LocalCosineReranker().rerank(hits, [1.0, 0.0])
    # With very different BM25 "a" stays on top via BM25 component.
    assert {h["_id"] for h in out} == {"a", "b"}
