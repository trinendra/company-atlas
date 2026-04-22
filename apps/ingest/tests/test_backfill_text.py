from company_atlas_ingest.backfill_embeddings import _doc_text


def test_doc_text_combines_fields():
    assert _doc_text({"name": "ACME", "industry": "Software", "domain": "acme.com"}) == "acme software acme.com"


def test_doc_text_falls_back_when_empty():
    assert _doc_text({}) == "unknown"


def test_doc_text_truncates_very_long():
    long = "a" * 10000
    t = _doc_text({"name": long, "industry": "x", "domain": "y"})
    assert len(t) < 10000
    assert t.endswith("…")
