"""Unpaywall and DOAJ fallback discovery for DAS Finder v3.2.8."""
import os
from urllib.parse import quote
from cache_store import lookup_path, read_json, write_json
from http_client import CLIENT

UA={"User-Agent":"DASFinder/3.3.0 (+open-research-discovery)"}

def _candidate(url, source, fmt, priority, authority, repository=False, reason=""):
    return {"url":url,"source":source,"format":fmt,"priority":priority,
            "authority":authority,"repository":repository,"headers":{},
            "fallback_reason":reason}

def unpaywall_candidates(doi, email=""):
    email=(email or os.getenv("UNPAYWALL_EMAIL","")).strip()
    if not email:
        return []
    p=lookup_path("unpaywall",doi)
    data=read_json(p)
    try:
        if data is None:
            data=CLIENT.get(
                f"https://api.unpaywall.org/v2/{quote(doi,safe='')}",
                params={"email":email},headers=UA,timeout=25
            ).json()
            write_json(p,data)
        locations=[]
        if data.get("best_oa_location"):
            locations.append(data["best_oa_location"])
        locations.extend(data.get("oa_locations") or [])
        out=[]
        seen=set()
        for loc in locations:
            if not loc:
                continue
            host=(loc.get("host_type") or "").lower()
            version=(loc.get("version") or "").lower()
            repository=host!="publisher"
            authority=("publisher_oa" if host=="publisher" else
                       "published_repository_copy" if "published" in version else
                       "accepted_manuscript" if "accepted" in version else
                       "repository_copy")
            base=70 if host=="publisher" else 74
            for field,fmt in (("url_for_pdf","pdf"),("url_for_landing_page","html"),("url","html")):
                url=loc.get(field)
                key=(url,fmt)
                if url and key not in seen:
                    seen.add(key)
                    out.append(_candidate(url,"unpaywall",fmt,base,authority,repository,"oa_discovery_fallback"))
        return out
    except Exception:
        return []

def doaj_candidates(doi):
    p=lookup_path("doaj",doi)
    data=read_json(p)
    try:
        if data is None:
            query=f'bibjson.identifier.id.exact:"{doi}"'
            data=CLIENT.get(
                f"https://doaj.org/api/search/articles/{quote(query,safe='')}",
                params={"pageSize":10},headers=UA,timeout=25
            ).json()
            write_json(p,data)
        out=[]
        seen=set()
        for result in data.get("results") or []:
            bib=result.get("bibjson") or {}
            ids=bib.get("identifier") or []
            if not any((x.get("type") or "").lower()=="doi" and (x.get("id") or "").lower()==doi.lower() for x in ids):
                continue
            for link in bib.get("link") or []:
                url=link.get("url")
                ctype=(link.get("content_type") or "").lower()
                fmt="pdf" if "pdf" in ctype or (url or "").lower().endswith(".pdf") else "html"
                key=(url,fmt)
                if url and key not in seen:
                    seen.add(key)
                    out.append(_candidate(url,"doaj",fmt,78,"publisher_oa",False,"doaj_article_record"))
        return out
    except Exception:
        return []
