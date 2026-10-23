from dataset_links import extract_das_links, normalize_dataset_identifier, compare_dataset_links


def test_extracts_url_and_bare_doi():
    text='Data are at https://osf.io/4fk9m/ and archived as 10.5281/zenodo.1234567.'
    links=extract_das_links(text)
    assert 'https://osf.io/4fk9m/' in links
    assert '10.5281/zenodo.1234567' in links


def test_doi_url_matches_bare_doi():
    assert normalize_dataset_identifier('https://doi.org/10.5281/zenodo.1234567') == '10.5281/zenodo.1234567'
    assert compare_dataset_links(
        'https://doi.org/10.5281/zenodo.1234567',
        ['10.5281/zenodo.1234567'],
    ) == 'EXACT_IDENTIFIER_MATCH'


def test_comparison_categories():
    assert compare_dataset_links('', []) == 'NEITHER_PRESENT'
    assert compare_dataset_links('https://osf.io/a', []) == 'SYMPLECTIC_ONLY'
    assert compare_dataset_links('', ['https://osf.io/a']) == 'DAS_ONLY'
    assert compare_dataset_links('https://osf.io/a', ['https://zenodo.org/record/1']) == 'BOTH_PRESENT_NO_MATCH'
