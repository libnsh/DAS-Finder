"""Regression tests for the Emerald TDM XML candidate route."""
from emerald_tdm import emerald_tdm_xml_candidate
from retrieval import all_candidates, authoritative_negative


def test_emerald_doi_gets_vor_xml_candidate():
    candidate = emerald_tdm_xml_candidate("10.1108/EJM-02-2023-0093")
    assert candidate == {
        "url": "https://www.emerald.com/insight/content/doi/10.1108/EJM-02-2023-0093/full/xml",
        "source": "emerald_tdm_xml",
        "format": "jats_xml",
        "priority": 8,
        "authority": "publisher_vor",
        "repository": False,
        "headers": {
            "Accept": "application/xml, application/jats+xml;q=0.9, */*;q=0.1",
        },
    }


def test_non_emerald_doi_has_no_emerald_candidate():
    assert emerald_tdm_xml_candidate("10.1177/03611981251355538") is None


def test_emerald_route_is_in_all_candidates_before_openalex_content(monkeypatch):
    monkeypatch.setattr("retrieval.epmc", lambda doi: [])
    monkeypatch.setattr("retrieval.unpaywall_candidates", lambda doi, email: [])
    monkeypatch.setattr("retrieval.doaj_candidates", lambda doi: [])
    monkeypatch.setattr("retrieval.local_pdf_candidate", lambda doi: None)
    monkeypatch.setattr("retrieval.springer_oa_candidate", lambda doi: None)
    monkeypatch.setattr("retrieval.wiley_candidate", lambda doi: None)

    work = {
        "id": "https://openalex.org/WTEST",
        "content_urls": {"grobid_xml": "https://content.openalex.org/works/WTEST.grobid-xml"},
        "has_content": {},
        "best_oa_location": None,
        "primary_location": None,
        "locations": [],
    }
    candidates = list(all_candidates("10.1108/EJM-02-2023-0093", work, ""))
    emerald = next(x for x in candidates if x["source"] == "emerald_tdm_xml")
    openalex = next(x for x in candidates if x["source"] == "openalex_content")
    assert emerald["priority"] < openalex["priority"]
    assert emerald["authority"] == "publisher_vor"


def test_failed_emerald_candidate_cannot_establish_authoritative_negative():
    candidate = emerald_tdm_xml_candidate("10.1108/EJM-02-2023-0093")
    analysis = {"article_like": False, "fulltext_complete": False}
    assert authoritative_negative(candidate, analysis) is False
