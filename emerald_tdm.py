"""Emerald Insight text-and-data-mining candidate generation."""
from urllib.parse import quote


def emerald_tdm_xml_candidate(doi: str):
    """Return Emerald's publisher-VOR XML text-mining candidate.

    Emerald journal DOIs use the 10.1108 prefix. The endpoint is advertised in
    Crossref metadata as application/xml, content-version=vor, and
    intended-application=text-mining. Actual access is institution/subscription
    dependent, so retrieval failures must fall through to other candidates.
    """
    value = (doi or "").strip()
    if not value.lower().startswith("10.1108/"):
        return None
    return {
        "url": f"https://www.emerald.com/insight/content/doi/{quote(value, safe='/')}/full/xml",
        "source": "emerald_tdm_xml",
        "format": "jats_xml",
        "priority": 8,
        "authority": "publisher_vor",
        "repository": False,
        "headers": {
            "Accept": "application/xml, application/jats+xml;q=0.9, */*;q=0.1",
        },
    }
