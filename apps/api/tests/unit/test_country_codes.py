from company_atlas_api.domain.country_codes import to_iso2, to_tier
from company_atlas_api.domain.enums import TierCountry


def test_to_iso2_canonical():
    assert to_iso2("United States") == "us"
    assert to_iso2("united kingdom") == "gb"
    assert to_iso2("INDIA") == "in"
    assert to_iso2("de") == "de"
    assert to_iso2("zz") == "zz"


def test_to_iso2_unknown():
    assert to_iso2(None) is None
    assert to_iso2("   ") is None
    assert to_iso2("atlantis") is None


def test_to_tier_maps_to_top_countries():
    assert to_tier("united states") is TierCountry.US
    assert to_tier("japan") is TierCountry.JP
    assert to_tier("ireland") is TierCountry.ROW  # not in tier-10
    assert to_tier(None) is TierCountry.ROW
