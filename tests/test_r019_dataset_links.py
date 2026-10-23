from dataset_links import extract_das_links


def test_spaced_dryad_doi_from_openalex_pdf():
    """Regression R019: bespoke:school_of_geography_2025:9."""
    text = (
        "The data that support the findings of this study are openly "
        "available in Dryad at https:// doi. org/ 10. 5061/ "
        "dryad. tb2rb p0ch."
    )
    links = extract_das_links(text)
    assert "https://doi.org/10.5061/dryad.tb2rbp0ch" in links


def test_normal_doi_url_remains_extractable():
    text = "Data are available at https://doi.org/10.5061/dryad.tb2rbp0ch."
    links = extract_das_links(text)
    assert "https://doi.org/10.5061/dryad.tb2rbp0ch" in links
