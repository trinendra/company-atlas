"""Builds the Elasticsearch request body from a `StructuredQuery`.

Split out from `ElasticsearchEngine` so it is pure, testable, and
reusable by the reranker (for `explain`/debug views).
"""

from __future__ import annotations

from typing import Any

from company_atlas_api.domain.models import StructuredQuery

# When a free-text query is present we search across these fields with
# field-level boosts. Ordered by signal strength.
_NAME_BOOST = 5.0
_DOMAIN_BOOST = 3.0
_INDUSTRY_BOOST = 2.0
_LOCALITY_BOOST = 1.0


class EsQueryBuilder:
    def build(
        self,
        q: StructuredQuery,
        *,
        page: int,
        page_size: int,
        sort_by: str,
        sort_order: str,
        query_vector: list[float] | None,
        use_rrf: bool = True,
    ) -> dict[str, Any]:
        filters = self._build_filters(q)
        should_text = [] if getattr(q, "vector_only", False) else self._build_text_clauses(q)

        bool_query: dict[str, Any] = {"filter": filters}
        if should_text:
            bool_query["should"] = should_text
            bool_query["minimum_should_match"] = 1
        else:
            bool_query["must"] = [{"match_all": {}}]

        from_ = (page - 1) * page_size
        source_excludes = ["embedding"]

        body: dict[str, Any] = {
            "from": from_,
            "size": page_size,
            "track_total_hits": True,
            "_source": {"excludes": source_excludes},
            "query": {"bool": bool_query},
            "aggs": self._aggs(),
            "sort": self._build_sort(sort_by, sort_order),
        }

        if query_vector is not None:
            # Smaller k than page_size*5 keeps HNSW work down; still enough for RRF vs BM25.
            knn_k = max(page_size * 2, 24)
            body["knn"] = {
                "field": "embedding",
                "query_vector": query_vector,
                "k": knn_k,
                "num_candidates": max(knn_k * 4, 100),
                "filter": filters if filters else None,
            }
            if body["knn"]["filter"] is None:
                del body["knn"]["filter"]
            if use_rrf:
                body["rank"] = {"rrf": {"window_size": max(page_size * 10, 100), "rank_constant": 60}}
        return body

    # ---------- helpers ----------

    @staticmethod
    def _build_filters(q: StructuredQuery) -> list[dict[str, Any]]:
        filters: list[dict[str, Any]] = []
        # User tags (Redis) are resolved upstream into `allowed_ids` by the search pipeline.
        if getattr(q, "allowed_ids", None):
            filters.append({"ids": {"values": list(q.allowed_ids)}})

        if q.industries:
            filters.append(
                {"terms": {"industry.keyword": [i.lower() for i in q.industries]}}
            )

        if q.size_ranges:
            filters.append({"terms": {"size_range": [s.value for s in q.size_ranges]}})

        if q.countries:
            filters.append({"terms": {"country": [c.lower() for c in q.countries]}})

        if q.city:
            filters.append({"match": {"locality.city": q.city}})

        if q.region:
            filters.append({"match": {"locality.region": q.region}})

        if q.founded_from is not None or q.founded_to is not None:
            rng: dict[str, Any] = {}
            if q.founded_from is not None:
                rng["gte"] = q.founded_from
            if q.founded_to is not None:
                rng["lte"] = q.founded_to
            filters.append({"range": {"year_founded": rng}})

        if q.employees_min is not None or q.employees_max is not None:
            rng = {}
            if q.employees_min is not None:
                rng["gte"] = q.employees_min
            if q.employees_max is not None:
                rng["lte"] = q.employees_max
            filters.append({"range": {"current_employee_estimate": rng}})

        return filters

    @staticmethod
    def _build_text_clauses(q: StructuredQuery) -> list[dict[str, Any]]:
        clauses: list[dict[str, Any]] = []
        if q.intent_text:
            clauses.append(
                {
                    "multi_match": {
                        "query": q.intent_text,
                        "type": "best_fields",
                        "tie_breaker": 0.2,
                        "fuzziness": "AUTO",
                        "fields": [
                            f"name^{_NAME_BOOST}",
                            f"domain^{_DOMAIN_BOOST}",
                            f"industry^{_INDUSTRY_BOOST}",
                            f"locality.city^{_LOCALITY_BOOST}",
                            f"locality.region^{_LOCALITY_BOOST}",
                        ],
                    }
                }
            )
            clauses.append(
                {
                    "match_phrase_prefix": {
                        "name": {"query": q.intent_text, "boost": 2.0, "max_expansions": 50}
                    }
                }
            )
        for term in q.expanded_terms:
            clauses.append(
                {"match": {"industry": {"query": term, "boost": 1.5}}}
            )
        return clauses

    @staticmethod
    def _aggs() -> dict[str, Any]:
        return {
            "industries": {"terms": {"field": "industry.keyword", "size": 15}},
            "countries": {"terms": {"field": "country", "size": 12}},
            "size_ranges": {"terms": {"field": "size_range", "size": 10}},
        }

    @staticmethod
    def _build_sort(sort_by: str, sort_order: str) -> list[Any]:
        order = "asc" if sort_order.lower() == "asc" else "desc"
        match sort_by:
            case "name":
                return [{"name.sort": {"order": order}}]
            case "size":
                return [{"current_employee_estimate": {"order": order, "missing": "_last"}}]
            case "founded":
                return [{"year_founded": {"order": order, "missing": "_last"}}]
            case _:
                return ["_score", {"current_employee_estimate": {"order": "desc", "missing": "_last"}}]
