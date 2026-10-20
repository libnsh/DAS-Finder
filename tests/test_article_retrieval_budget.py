from pipeline import _dedupe_candidates, ARTICLE_RETRIEVAL_BUDGET_SECONDS


def test_article_budget_constant():
    assert ARTICLE_RETRIEVAL_BUDGET_SECONDS == 240


def test_exact_duplicate_candidates_are_removed():
    candidates = [
        {'source':'openalex_oa','format':'pdf','url':'https://example.test/a'},
        {'source':'openalex_oa','format':'pdf','url':'https://example.test/a'},
        {'source':'openalex_oa','format':'html','url':'https://example.test/b'},
    ]
    result = _dedupe_candidates(candidates)
    assert len(result) == 2
    assert result[0]['url'] == 'https://example.test/a'
    assert result[1]['url'] == 'https://example.test/b'


def test_same_target_url_is_attempted_once():
    candidates = [
        {
            "source": "openalex_oa",
            "format": "pdf",
            "url": "https://example.test/a",
        },
        {
            "source": "openalex_repository",
            "format": "pdf",
            "url": "https://example.test/a",
        },
    ]

    result = _dedupe_candidates(candidates)

    assert len(result) == 1
    assert result[0]["url"] == "https://example.test/a"
