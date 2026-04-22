"""Resolve which Elasticsearch alias(es) a query should hit.

Two collaborating classes:
- `CountryRouter` (ingest-side): raw country text -> TierCountry.
- `IndexResolver` (query-side):  list of TierCountry -> list of aliases.

Both share the same tier definition so we can't drift.
"""

from __future__ import annotations

from collections.abc import Sequence

from company_atlas_api.core.settings import Settings
from company_atlas_api.domain.country_codes import to_tier
from company_atlas_api.domain.enums import TierCountry


class CountryRouter:
    """Map normalized country text to a `TierCountry`.

    This is the indexing-side counterpart. We keep it here (rather than
    in `apps/ingest`) so there is a single source of truth.
    """

    def route(self, raw_country: str | None) -> TierCountry:
        return to_tier(raw_country)


class IndexResolver:
    """Pick aliases for a query based on which countries it targets."""

    def __init__(self, settings: Settings) -> None:
        self._prefix = settings.es_index_prefix

    @property
    def global_alias(self) -> str:
        return f"{self._prefix}_all"

    def alias_for(self, tier: TierCountry) -> str:
        return f"{self._prefix}_{tier.value}"

    def resolve(self, countries: Sequence[str]) -> list[str]:
        """Return the aliases to query.

        - No countries constraint -> `companies_all` (single alias, all tiers).
        - Otherwise, one alias per targeted tier (`companies_row` for non-tier ISO2).
        """
        if not countries:
            return [self.global_alias]

        tiers: list[TierCountry] = []
        seen: set[str] = set()
        for c in countries:
            tier = to_tier(c)
            if tier.value not in seen:
                seen.add(tier.value)
                tiers.append(tier)
        return [self.alias_for(t) for t in tiers]
