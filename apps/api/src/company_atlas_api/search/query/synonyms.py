"""Deterministic fallback for query understanding.

When the LLM stage is disabled or errors, this module:
- Detects common industry vocabulary (tech/software/fintech/etc.).
- Detects US state / major city / country mentions.
- Populates `expanded_terms` used by the search engine to widen recall.
"""

from __future__ import annotations

import re

from company_atlas_api.core.logging import get_logger
from company_atlas_api.domain.country_codes import to_tier
from company_atlas_api.domain.models import SearchQuery, StructuredQuery

log = get_logger(__name__)


# Vocabulary -> canonical industry/expansion terms.
_INDUSTRY_PATTERNS: list[tuple[re.Pattern[str], list[str]]] = [
    (re.compile(r"\b(tech|technology|software|saas|it services)\b", re.I),
     ["technology", "software", "information technology and services", "computer software"]),
    (re.compile(r"\b(fintech|financial technology)\b", re.I),
     ["fintech", "financial services", "banking"]),
    (re.compile(r"\b(biotech|biotechnology|life sciences)\b", re.I),
     ["biotechnology", "pharmaceuticals"]),
    (re.compile(r"\b(health|healthcare|health care|hospital)\b", re.I),
     ["healthcare", "hospital & health care", "medical"]),
    (re.compile(r"\b(ai|artificial intelligence|ml|machine learning)\b", re.I),
     ["artificial intelligence", "machine learning", "computer software"]),
    (re.compile(r"\b(cyber|cybersecurity|cyber security|infosec)\b", re.I),
     ["computer & network security"]),
    (re.compile(r"\b(edtech|education)\b", re.I),
     ["education technology", "higher education", "e-learning"]),
    (re.compile(r"\b(automotive|auto|car)\b", re.I),
     ["automotive"]),
    (re.compile(r"\b(retail|e-?commerce|online retail)\b", re.I),
     ["retail", "ecommerce", "internet retail"]),
]

_US_STATE_TO_CITY_HINT: dict[str, str] = {
    "california": "california",
    "new york": "new york",
    "texas": "texas",
    "washington": "washington",
    "massachusetts": "massachusetts",
    "illinois": "illinois",
    "florida": "florida",
}

_COUNTRIES = re.compile(
    r"\b(united states|usa|us|united kingdom|uk|england|india|germany|france|brazil|argentina|japan|china|canada|australia|spain|italy|netherlands|mexico|singapore|south korea|russia|south africa|ireland|switzerland|sweden|norway|denmark|finland|poland|turkey|israel|indonesia|philippines|vietnam|thailand|portugal|belgium|austria)\b",
    re.I,
)


class SynonymExpander:
    """Enrich an already-built StructuredQuery with inferred terms."""

    def expand(self, structured: StructuredQuery, q: str | None) -> StructuredQuery:
        if not q:
            return structured

        expanded: list[str] = list(structured.expanded_terms)
        industries: list[str] = list(structured.industries)
        countries: list[str] = list(structured.countries)
        city = structured.city
        region = structured.region

        for pattern, terms in _INDUSTRY_PATTERNS:
            if pattern.search(q):
                for term in terms:
                    if term not in industries:
                        industries.append(term)
                    if term not in expanded:
                        expanded.append(term)

        for country_name in _COUNTRIES.findall(q):
            tier = to_tier(country_name)
            code = tier.value
            if code != "row" and code not in countries:
                countries.append(code)

        ql = q.lower()
        for state, hint in _US_STATE_TO_CITY_HINT.items():
            if state in ql and region is None:
                region = hint
                if "us" not in countries:
                    countries.append("us")
                break

        return structured.model_copy(
            update={
                "industries": industries,
                "countries": countries,
                "city": city,
                "region": region,
                "expanded_terms": expanded,
            }
        )
