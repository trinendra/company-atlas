"""Country name -> ISO-2 code mapping (duplicated from the API so the
ingest app has no hard dependency on the API package).

If one map diverges from the other, tests in both packages will fail.
"""

from __future__ import annotations

TIER_COUNTRIES: frozenset[str] = frozenset(
    {"us", "in", "gb", "de", "fr", "br", "ar", "jp", "cn", "ca"}
)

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
    "ireland": "ie",
    "switzerland": "ch",
    "sweden": "se",
    "norway": "no",
    "denmark": "dk",
    "finland": "fi",
    "poland": "pl",
    "turkey": "tr",
    "israel": "il",
    "united arab emirates": "ae",
    "uae": "ae",
    "saudi arabia": "sa",
    "new zealand": "nz",
    "indonesia": "id",
    "philippines": "ph",
    "vietnam": "vn",
    "thailand": "th",
    "russia": "ru",
    "russian federation": "ru",
    "south africa": "za",
    "portugal": "pt",
    "belgium": "be",
    "austria": "at",
    "czech republic": "cz",
    "hungary": "hu",
    "greece": "gr",
    "romania": "ro",
    "malaysia": "my",
    "hong kong": "hk",
    "taiwan": "tw",
    "chile": "cl",
    "colombia": "co",
    "peru": "pe",
    "egypt": "eg",
    "nigeria": "ng",
    "kenya": "ke",
}


def to_iso2(raw: str | None) -> str | None:
    if not raw:
        return None
    key = raw.strip().lower()
    if len(key) == 2 and key.isalpha():
        return key
    return _NAME_TO_ISO2.get(key)


def to_tier(raw: str | None) -> str:
    code = to_iso2(raw)
    if code and code in TIER_COUNTRIES:
        return code
    return "row"
