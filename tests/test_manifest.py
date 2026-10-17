from api.monitor import ApiUsage
from corpus.manifest import create_manifest

def test_manifest_preserves_query():
    m = create_manifest(2025, "https://example.test/q", 4, 4, 4, True, ApiUsage())
    assert m["query_url"] == "https://example.test/q"
    assert m["complete"] is True
    assert m["publication_year"] == 2025
