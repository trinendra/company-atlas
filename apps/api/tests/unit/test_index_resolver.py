from company_atlas_api.core.settings import Settings
from company_atlas_api.search.engine.index_resolver import CountryRouter, IndexResolver


def _settings() -> Settings:
    return Settings(es_index_prefix="companies")


def test_resolve_no_countries_returns_global_alias():
    r = IndexResolver(_settings())
    assert r.resolve([]) == ["companies_all"]


def test_resolve_tier_country():
    r = IndexResolver(_settings())
    assert r.resolve(["us", "in"]) == ["companies_us", "companies_in"]


def test_resolve_row_for_non_tier_country():
    r = IndexResolver(_settings())
    assert r.resolve(["ie", "ch"]) == ["companies_row"]


def test_resolve_dedupes_row():
    r = IndexResolver(_settings())
    assert r.resolve(["ie", "ch", "us"]) == ["companies_row", "companies_us"]


def test_router_maps_countries_consistently():
    cr = CountryRouter()
    assert cr.route("United States").value == "us"
    assert cr.route("Japan").value == "jp"
    assert cr.route("Ireland").value == "row"
