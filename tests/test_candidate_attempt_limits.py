from pipeline import _prepare_candidates, SOURCE_ATTEMPT_LIMITS


def test_openalex_oa_is_capped_at_three_unique_urls():
    candidates = [
        {'source': 'openalex_oa', 'format': 'pdf', 'url': f'https://example.test/{i}'}
        for i in range(10)
    ]
    result = _prepare_candidates(candidates)
    assert SOURCE_ATTEMPT_LIMITS['openalex_oa'] == 3
    assert len(result) == 3
    assert [x['url'] for x in result] == [
        'https://example.test/0',
        'https://example.test/1',
        'https://example.test/2',
    ]


def test_same_url_is_attempted_once_across_source_labels():
    candidates = [
        {'source': 'openalex_oa', 'format': 'pdf', 'url': 'https://example.test/a'},
        {'source': 'openalex_repository', 'format': 'html', 'url': 'https://example.test/a/'},
        {'source': 'unpaywall', 'format': 'pdf', 'url': 'https://example.test/b'},
    ]
    result = _prepare_candidates(candidates)
    assert len(result) == 2
    assert result[0]['source'] == 'openalex_oa'
    assert result[1]['source'] == 'unpaywall'


def test_other_source_families_keep_existing_order():
    candidates = [
        {'source': 'europe_pmc', 'format': 'xml', 'url': 'https://example.test/epmc'},
        {'source': 'doi_publisher', 'format': 'html', 'url': 'https://example.test/publisher'},
        {'source': 'unpaywall', 'format': 'pdf', 'url': 'https://example.test/unpaywall'},
    ]
    assert _prepare_candidates(candidates) == candidates
