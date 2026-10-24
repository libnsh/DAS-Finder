"""Springer Nature Open Access JATS candidate for DAS Finder.
Credentials are read from SPRINGER_API_KEY unless supplied explicitly. The API
key is placed only in the local request URL; queue provenance uses a safe URL.
"""
from __future__ import annotations
import os
from urllib.parse import urlencode
BASE_URL="https://api.springernature.com/openaccess/jats"
SPRINGER_DOI_PREFIXES=("10.1007/","10.1038/","10.1186/","10.1134/")
def configured_springer_key(value: str="")->str:return (value or os.getenv("SPRINGER_API_KEY","")).strip()
def is_springer_family_doi(doi: str)->bool:return (doi or "").strip().lower().startswith(SPRINGER_DOI_PREFIXES)
def springer_oa_candidate(doi: str,api_key: str="")->dict|None:
 key=configured_springer_key(api_key);normalized=(doi or "").strip().lower()
 if not key or not is_springer_family_doi(normalized):return None
 query=urlencode({"q":f'(doi:"{normalized}")',"api_key":key})
 return {"source":"springer_oa","url":f"{BASE_URL}?{query}","format":"jats_xml","headers":{"Accept":"application/xml, text/xml;q=0.9, */*;q=0.1"},"provenance_url":BASE_URL}
