"""Regression tests for the SAGE TDM JATS XML retrieval route."""

from retrieval import all_candidates
from sage_tdm import sage_tdm_xml_candidate


def test_sage_doi_gets_vor_jats_xml_candidate():
    candidate = sage_tdm_xml_candidate("10.1177/03611981251355538")

    assert candidate == {
        "url": "https://journals.sagepub.com/doi/full-xml/10.1177/03611981251355538",
        "source": "sage_tdm_xml",
        "format": "jats_xml",
        "priority": 8,
        "authority": "publisher_vor",
        "repository": False,
        "headers": {
            "Accept": "application/xml, application/jats+xml;q=0.9, */*;q=0.1",
        },
    }


def test_non_sage_doi_has_no_sage_candidate():
    assert sage_tdm_xml_candidate("10.1111/dme.15506") is None


def test_sage_route_is_in_all_candidates_before_openalex_content(monkeypatch):
    # Keep this test offline and prevent unrelated remote candidate discovery.
    monkeypatch.setattr("retrieval.epmc", lambda doi: [])
    monkeypatch.setattr("retrieval.unpaywall_candidates", lambda doi, email: [])
    monkeypatch.setattr("retrieval.doaj_candidates", lambda doi: [])
    monkeypatch.setattr("retrieval.local_pdf_candidate", lambda doi: None)
    monkeypatch.setattr("retrieval.springer_oa_candidate", lambda doi: None)
    monkeypatch.setattr("retrieval.wiley_candidate", lambda doi: None)

    work = {
        "id": "https://openalex.org/WTEST",
        "content_urls": {
            "grobid_xml": "https://content.openalex.org/works/WTEST.grobid-xml",
        },
        "has_content": {},
        "best_oa_location": None,
        "primary_location": None,
        "locations": [],
    }

    candidates = list(all_candidates("10.1177/03611981251355538", work, ""))
    sage = next(item for item in candidates if item["source"] == "sage_tdm_xml")
    openalex = next(item for item in candidates if item["source"] == "openalex_content")

    assert sage["priority"] < openalex["priority"]
    assert sage["authority"] == "publisher_vor"
    assert sage["format"] == "jats_xml"
