"""Per-country locale profiles.

Encapsulates regional behavioral differences:
- Language analyzer for text fields.
- Localized employee-size buckets used when rendering size UI.
- Default sort tie-breakers.

Profiles are data, not behavior. Consumers read them via `get_locale_profile`.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from company_atlas_api.domain.enums import TierCountry


class LocaleProfile(BaseModel):
    model_config = ConfigDict(frozen=True)

    country: TierCountry
    language_analyzer: str
    size_bucket_overrides: tuple[tuple[str, tuple[int, int | None]], ...] = ()


_PROFILES: dict[TierCountry, LocaleProfile] = {
    TierCountry.US: LocaleProfile(country=TierCountry.US, language_analyzer="english"),
    TierCountry.IN: LocaleProfile(country=TierCountry.IN, language_analyzer="english"),
    TierCountry.GB: LocaleProfile(country=TierCountry.GB, language_analyzer="english"),
    TierCountry.DE: LocaleProfile(country=TierCountry.DE, language_analyzer="german"),
    TierCountry.FR: LocaleProfile(country=TierCountry.FR, language_analyzer="french"),
    TierCountry.BR: LocaleProfile(country=TierCountry.BR, language_analyzer="brazilian"),
    TierCountry.AR: LocaleProfile(country=TierCountry.AR, language_analyzer="spanish"),
    TierCountry.JP: LocaleProfile(
        country=TierCountry.JP,
        language_analyzer="kuromoji",
        size_bucket_overrides=(
            ("small_jp", (1, 50)),
            ("mid_jp", (51, 300)),
            ("large_jp", (301, 1000)),
            ("enterprise_jp", (1001, None)),
        ),
    ),
    TierCountry.CN: LocaleProfile(country=TierCountry.CN, language_analyzer="smartcn"),
    TierCountry.CA: LocaleProfile(country=TierCountry.CA, language_analyzer="english"),
    TierCountry.ROW: LocaleProfile(country=TierCountry.ROW, language_analyzer="standard"),
}


def get_locale_profile(country: TierCountry) -> LocaleProfile:
    return _PROFILES[country]


def all_profiles() -> dict[TierCountry, LocaleProfile]:
    return dict(_PROFILES)
