from company_atlas_api.domain.enums import SizeBucket
from company_atlas_api.domain.models import StructuredQuery
from company_atlas_api.search.engine.query_builder import EsQueryBuilder


def _q(**overrides) -> StructuredQuery:
    base = dict(
        intent_text="tech companies",
        industries=["technology"],
        size_ranges=[SizeBucket.ENTERPRISE],
        countries=["us"],
        city="san francisco",
        region=None,
        founded_from=2000,
        founded_to=2024,
        employees_min=None,
        employees_max=None,
        tags=[],
        expanded_terms=["software"],
    )
    base.update(overrides)
    return StructuredQuery(**base)


def test_build_produces_filter_clauses():
    b = EsQueryBuilder().build(_q(), page=1, page_size=20, sort_by="relevance", sort_order="desc", query_vector=None)
    filters = b["query"]["bool"]["filter"]
    # Industry, size, country, city, year range all present.
    kinds = [list(f.keys())[0] for f in filters]
    assert "terms" in kinds
    assert "match" in kinds
    assert "range" in kinds
    # No kNN without vector.
    assert "knn" not in b
    assert "aggs" in b and "industries" in b["aggs"]


def test_build_adds_knn_and_rrf_when_vector_present():
    vec = [0.1] * 384
    b = EsQueryBuilder().build(_q(), page=1, page_size=20, sort_by="relevance", sort_order="desc", query_vector=vec)
    assert b["knn"]["field"] == "embedding"
    assert b["knn"]["query_vector"] == vec
    assert b["rank"]["rrf"]["rank_constant"] == 60


def test_build_can_disable_rrf_when_vector_present():
    vec = [0.1] * 384
    b = EsQueryBuilder().build(
        _q(),
        page=1,
        page_size=20,
        sort_by="relevance",
        sort_order="desc",
        query_vector=vec,
        use_rrf=False,
    )
    assert "knn" in b
    assert "rank" not in b


def test_vector_only_disables_text_should_clauses():
    vec = [0.1] * 384
    q = _q()
    q = q.model_copy(update={"vector_only": True})
    b = EsQueryBuilder().build(q, page=1, page_size=20, sort_by="relevance", sort_order="desc", query_vector=vec)
    bool_q = b["query"]["bool"]
    assert "should" not in bool_q


def test_build_adds_ids_filter_when_allowed_ids_set_for_tag_filter():
    q = _q()
    q = q.model_copy(update={"allowed_ids": ["c1", "c2"]})
    b = EsQueryBuilder().build(q, page=1, page_size=20, sort_by="relevance", sort_order="desc", query_vector=None)
    filters = b["query"]["bool"]["filter"]
    assert {"ids": {"values": ["c1", "c2"]}} in filters


def test_pagination_from_offset():
    b = EsQueryBuilder().build(_q(), page=3, page_size=10, sort_by="relevance", sort_order="desc", query_vector=None)
    assert b["from"] == 20
    assert b["size"] == 10


def test_sort_by_name_uses_sort_field():
    b = EsQueryBuilder().build(_q(), page=1, page_size=5, sort_by="name", sort_order="asc", query_vector=None)
    assert b["sort"] == [{"name.sort": {"order": "asc"}}]
