from company_atlas_api.domain.models import FilterParams, SearchQuery
from company_atlas_api.search.query.base import DeterministicQueryUnderstanding


async def test_deterministic_qu_infers_us_and_california_and_industry():
    qu = DeterministicQueryUnderstanding()
    q = SearchQuery(q="tech companies in california", filters=FilterParams())
    s = await qu.understand(q)
    assert s.region == "california"
    assert "us" in s.countries
    assert len(s.industries) > 0

