"""SAGE Journals text-and-data-mining candidate generation."""
from urllib.parse import quote


def sage_tdm_xml_candidate(doi: str):
    """Return the SAGE version-of-record JATS XML candidate for a SAGE DOI.

    SAGE exposes Crossref text-mining links using the stable form
    https://journals.sagepub.com/doi/full-xml/{doi}. Access is authorized by
    source IP, so no credential is stored in DAS Finder.
    """
    value = (doi or "").strip().lower()
    if not value.startswith("10.1177/"):
        return None
    return {
        "url": f"https://journals.sagepub.com/doi/full-xml/{quote(value, safe='/')}",
        "source": "sage_tdm_xml",
        "format": "jats_xml",
        "priority": 8,
        "authority": "publisher_vor",
        "repository": False,
        "headers": {
            "Accept": "application/xml, application/jats+xml;q=0.9, */*;q=0.1",
        },
    }
