"""Country name -> ISO-3166-1 alpha-2 code mapping.

The dataset stores countries as free-form strings (e.g. "united states",
"united kingdom"). This module normalizes them to a two-letter code so
we can index and route deterministically.

Kept intentionally compact. The full IANA/ISO list can be plugged in
later; what matters here is that the top-10 countries we tier on always
resolve, and everything else falls back to the source text (which then
routes to `companies_row`).
"""

from __future__ import annotations

from company_atlas_api.domain.enums import TierCountry

_NAME_TO_ISO2: dict[str, str] = {
    "united states": "us",
    "usa": "us",
    "us": "us",
    "u.s.": "us",
    "u.s.a.": "us",
    "united kingdom": "gb",
    "uk": "gb",
    "great britain": "gb",
    "england": "gb",
    "india": "in",
    "germany": "de",
    "france": "fr",
    "brazil": "br",
    "argentina": "ar",
    "japan": "jp",
    "china": "cn",
    "canada": "ca",
    "australia": "au",
    "spain": "es",
    "italy": "it",
    "netherlands": "nl",
    "mexico": "mx",
    "singapore": "sg",
    "south korea": "kr",
    "korea, republic of": "kr",
    "russia": "ru",
    "russian federation": "ru",
    "south africa": "za",
    "ireland": "ie",
    "switzerland": "ch",
    "sweden": "se",
    "norway": "no",
    "denmark": "dk",
    "finland": "fi",
    "poland": "pl",
    "turkey": "tr",
    "israel": "il",
    "uae": "ae",
    "united arab emirates": "ae",
    "saudi arabia": "sa",
    "new zealand": "nz",
    "indonesia": "id",
    "philippines": "ph",
    "vietnam": "vn",
    "thailand": "th",
    "pakistan": "pk",
    "bangladesh": "bd",
    "chile": "cl",
    "colombia": "co",
    "peru": "pe",
    "egypt": "eg",
    "nigeria": "ng",
    "kenya": "ke",
    "portugal": "pt",
    "belgium": "be",
    "austria": "at",
    "czech republic": "cz",
    "czechia": "cz",
    "hungary": "hu",
    "greece": "gr",
    "romania": "ro",
    "malaysia": "my",
    "hong kong": "hk",
    "taiwan": "tw",
}

_TIER_COUNTRY_CODES: set[str] = {c.value for c in TierCountry if c is not TierCountry.ROW}


def to_iso2(raw: str | None) -> str | None:
    """Return a two-letter lowercase country code, or None if unknown."""
    if not raw:
        return None
    key = raw.strip().lower()
    if len(key) == 2 and key.isalpha():
        return key
    return _NAME_TO_ISO2.get(key)


def to_tier(raw: str | None) -> TierCountry:
    """Resolve raw text to a TierCountry. Unknowns map to ROW."""
    code = to_iso2(raw)
    if code in _TIER_COUNTRY_CODES:
        return TierCountry(code)
    return TierCountry.ROW
