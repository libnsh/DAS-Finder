from corpus.openalex import build_query, public_query_url

def test_query_contains_leeds_year_and_type():
    url, params = build_query(2025)
    f = params["filter"]
    assert "I130828816" in f
    assert "publication_year:2025" in f
    assert "type:article" in f
    assert "api_key=" not in public_query_url(2025)
