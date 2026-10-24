import os

from springer_oa import (
    BASE_URL,
    configured_springer_key,
    is_springer_family_doi,
    springer_oa_candidate,
)


def test_scope():
    assert is_springer_family_doi("10.1038/s41594-025-01517-5")
    assert is_springer_family_doi("10.1007/example")
    assert not is_springer_family_doi("10.1016/example")


def test_candidate_requires_key(monkeypatch):
    monkeypatch.delenv("SPRINGER_API_KEY", raising=False)
    assert springer_oa_candidate("10.1038/s41594-025-01517-5") is None


def test_candidate_is_jats_and_has_safe_provenance():
    candidate = springer_oa_candidate(
        "10.1038/s41594-025-01517-5",
        api_key="secret-test-key",
    )
    assert candidate["source"] == "springer_oa"
    assert candidate["format"] == "jats_xml"
    assert candidate["url"].startswith(BASE_URL + "?")
    assert "secret-test-key" in candidate["url"]
    assert candidate["provenance_url"] == BASE_URL
    assert "secret-test-key" not in candidate["provenance_url"]
