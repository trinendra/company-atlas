"""Search engine: index resolution + Elasticsearch query execution."""

from company_atlas_api.search.engine.base import SearchEngine, SearchEngineResult
from company_atlas_api.search.engine.elasticsearch_engine import ElasticsearchEngine
from company_atlas_api.search.engine.index_resolver import CountryRouter, IndexResolver

__all__ = [
    "CountryRouter",
    "ElasticsearchEngine",
    "IndexResolver",
    "SearchEngine",
    "SearchEngineResult",
]
