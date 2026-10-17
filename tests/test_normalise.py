from corpus.normalise import normalise_work

def test_normalise_minimal_work():
    r = normalise_work({"id":"https://openalex.org/W1","title":"Test","publication_year":2025,"authorships":[],"open_access":{"is_oa":True,"oa_status":"gold"}})
    assert r.openalex_id.endswith("W1")
    assert r.title == "Test"
    assert r.is_oa is True
    assert r.doi is None
