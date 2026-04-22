from company_atlas_ingest.normalizer import RowNormalizer


def _row(**over):
    base = {
        "": "5872184",
        "name": "IBM",
        "domain": "IBM.COM",
        "year founded": "1911.0",
        "industry": "Information Technology and Services",
        "size range": "10001+",
        "locality": "new york, new york, united states",
        "country": "united states",
        "linkedin url": "linkedin.com/company/ibm",
        "current employee estimate": "274047",
        "total employee estimate": "716906",
    }
    base.update(over)
    return base


def test_normalize_happy_path():
    doc = RowNormalizer().normalize(_row())
    assert doc is not None
    assert doc.id == "5872184"
    assert doc.tier == "us"
    assert doc.body["name"] == "ibm"
    assert doc.body["domain"] == "ibm.com"
    assert doc.body["year_founded"] == 1911
    assert doc.body["country"] == "us"
    assert doc.body["industry"] == "information technology and services"
    assert doc.body["locality"]["city"] == "new york"
    assert doc.body["current_employee_estimate"] == 274_047


def test_unknown_country_routes_to_row():
    doc = RowNormalizer().normalize(_row(country="Atlantis"))
    assert doc is not None
    assert doc.tier == "row"


def test_missing_name_drops_row():
    doc = RowNormalizer().normalize(_row(name=""))
    assert doc is None


def test_missing_year_is_none_not_crash():
    doc = RowNormalizer().normalize(_row(**{"year founded": ""}))
    assert doc.body["year_founded"] is None


def test_locality_partial():
    doc = RowNormalizer().normalize(_row(locality="lagos, nigeria"))
    assert doc.body["locality"]["city"] == "lagos"
    assert doc.body["locality"]["region"] == "nigeria"
    assert doc.body["locality"]["country_text"] is None


def test_size_range_whitespace_is_normalized():
    # The Kaggle CSV has "11 - 50" / "1,001 - 5,000" / "10001+" — all should canonicalize.
    assert RowNormalizer().normalize(_row(**{"size range": "11 - 50"})).body["size_range"] == "11-50"
    assert RowNormalizer().normalize(_row(**{"size range": "1,001 - 5,000"})).body["size_range"] == "1001-5000"
    assert RowNormalizer().normalize(_row(**{"size range": "10001+"})).body["size_range"] == "10001+"
    assert RowNormalizer().normalize(_row(**{"size range": ""})).body["size_range"] is None
