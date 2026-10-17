"""Conservative document-role checks for DAS Finder.
Metadata/CRIS landing pages remain discovery evidence, not evidence that a DAS is absent.
"""
import re
from urllib.parse import urlparse

_METADATA_HOST_HINTS = (
    "research.ed.ac.uk", "pure.", "researchportal.", "repository.",
    "eprints.", "orcid.org", "pubmed.ncbi.nlm.nih.gov"
)
_ARTICLE_SECTIONS = re.compile(r"(?im)^\s*(?:#\s*)?(abstract|introduction|methods?|results?|discussion|conclusions?)\s*$")
_METADATA_LABELS = re.compile(r"(?im)^\s*(?:AB|KW|UR|DO|U2|PY|Y1|SN|JO|JF|M3)\s*[-:]\s+")

def is_metadata_only_html(text, url="", fmt=""):
    """True only for strong metadata/landing-page signatures.

    Deliberately conservative: a long document with several article sections is retained,
    even when hosted by a repository. PDF/XML are never rejected here.
    """
    if str(fmt or "").lower() not in {"html", "htm", ""}:
        return False
    t=str(text or "")
    low=t.lower()
    sections=len(set(m.group(1).lower() for m in _ARTICLE_SECTIONS.finditer(t)))
    if sections >= 3 and len(t) >= 10000:
        return False
    host=urlparse(str(url or "")).netloc.lower()
    metadata_signals=sum(x in low for x in (
        "publication overview", "fingerprint", "cite this", "export citation",
        "research output", "scopus", "bibliographical note", "keywords"
    ))
    labelled=len(_METADATA_LABELS.findall(t)) >= 3
    short_landing=len(t) < 12000 and sections < 2
    host_hint=any(x in host for x in _METADATA_HOST_HINTS)
    return bool((host_hint and short_landing and metadata_signals >= 1) or
                (short_landing and metadata_signals >= 3) or labelled)
