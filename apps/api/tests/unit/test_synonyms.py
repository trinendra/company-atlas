from company_atlas_api.domain.models import FilterParams, SearchQuery, StructuredQuery
from company_atlas_api.search.query.synonyms import SynonymExpander


def _base() -> StructuredQuery:
    return StructuredQuery.from_filters("tech companies in california", FilterParams())


def test_expands_tech_to_related_industries():
    out = SynonymExpander().expand(_base(), "tech companies in california")
    assert "technology" in out.industries
    assert "software" in out.industries
    assert "technology" in out.expanded_terms


def test_detects_california_as_region_and_us_country():
    out = SynonymExpander().expand(_base(), "tech companies in california")
    assert out.region == "california"
    assert "us" in out.countries


def test_detects_country_names():
    base = StructuredQuery.from_filters("software in germany", FilterParams())
    out = SynonymExpander().expand(base, "software in germany")
    assert "de" in out.countries


def test_no_query_returns_input_unchanged():
    base = StructuredQuery.from_filters(None, FilterParams())
    out = SynonymExpander().expand(base, None)
    assert out == base
