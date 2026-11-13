import os,re
from urllib.parse import quote,urlparse
from cache_store import lookup_path,read_json,write_json
from http_client import CLIENT
from wiley_tdm_fallback import candidate as wiley_candidate
from local_pdf_ingest import local_pdf_candidate
from springer_oa import springer_oa_candidate
from sage_tdm import sage_tdm_xml_candidate
from emerald_tdm import emerald_tdm_xml_candidate
from oa_fallbacks import unpaywall_candidates,doaj_candidates
def host_of(u):return urlparse(u or "").netloc.lower()
def repo(u):return any(x in (u or "").lower() for x in ["whiterose.ac.uk","repository.","eprints.","researchonline","pure.","osf.io"])
def cand(u,s,f,p,a="discovery",r=False,headers=None):return {"url":u,"source":s,"format":f,"priority":p,"authority":a,"repository":r,"headers":headers or {}}
def authoritative_negative(c,a):
 u=(c.get("url") or "").lower()
 if any(x in u for x in ("_reference.pdf","figure.pdf","supplement","supporting-information")):return False
 return c.get("authority") in {"publisher_vor","publisher_oa","verified_published_version"} and a.get("article_like") and a.get("fulltext_complete")
def openalex(w):
 out=[];urls=w.get("content_urls") or {};flags=w.get("has_content") or {};wid=str(w.get("id") or "").rsplit("/",1)[-1];xml=urls.get("grobid_xml") or urls.get("tei_xml");pdf=urls.get("pdf")
 if xml:out.append(cand(xml,"openalex_content","tei_xml",10,"trusted_archive"))
 elif re.fullmatch(r"W\d+",wid) and (flags.get("grobid_xml") or flags.get("tei_xml")):out.append(cand(f"https://content.openalex.org/works/{wid}.grobid-xml","openalex_content","tei_xml",10,"trusted_archive"))
 if pdf:out.append(cand(pdf,"openalex_content","pdf",12,"trusted_archive"))
 elif re.fullmatch(r"W\d+",wid) and flags.get("pdf"):out.append(cand(f"https://content.openalex.org/works/{wid}.pdf","openalex_content","pdf",12,"trusted_archive"))
 for loc in [w.get("best_oa_location"),w.get("primary_location")]+(w.get("locations") or []):
  if not loc:continue
  for field,fmt in (("pdf_url","pdf"),("landing_page_url","html")):
   u=loc.get(field)
   if u:out.append(cand(u,"openalex_repository" if repo(u) else "openalex_oa",fmt,60 if repo(u) else 30,"repository_copy" if repo(u) else "publisher_oa",repo(u)))
 return out
def epmc(d):
 p=lookup_path("epmc",d);x=read_json(p)
 try:
  if x is None:x=CLIENT.get("https://www.ebi.ac.uk/europepmc/webservices/rest/search",params={"query":f'DOI:"{d}"',"format":"json","resultType":"lite"},timeout=20).json();write_json(p,x)
  return [cand(f"https://www.ebi.ac.uk/europepmc/webservices/rest/{z['pmcid']}/fullTextXML","europe_pmc","tei_xml",15,"trusted_archive") for z in (((x or {}).get("resultList") or {}).get("result") or []) if z.get("pmcid") and str(z.get("doi") or "").lower()==d]
 except Exception:return []
def all_candidates(d,w,unpaywall_email=""):
 out=[]
 sage=sage_tdm_xml_candidate(d)
 if sage:out.append(sage)
 emerald=emerald_tdm_xml_candidate(d)
 if emerald:out.append(emerald)
 lc=local_pdf_candidate(d)
 if lc:out.append(lc)
 sc=springer_oa_candidate(d)
 if sc:sc["priority"]=14;sc["authority"]="publisher_oa";sc["repository"]=False;out.append(sc)
 out+=openalex(w)+epmc(d)+[cand(f"https://doi.org/{d}","doi_publisher","html",20,"publisher_vor")]
 out+=unpaywall_candidates(d,unpaywall_email)+doaj_candidates(d)
 if d.startswith("10.1080/"):
  out.append(cand(f"https://www.tandfonline.com/doi/full-xml/{d}","tandf_tdm_xml","jats_xml",8,"publisher_vor"))
  out.append(cand(f"https://www.tandfonline.com/doi/figure/{d}?scroll=top&needAccess=true","tandf_figures_data","html",19,"publisher_das_page"))
 if d.startswith("10.1016/") and os.getenv("ELSEVIER_API_KEY"):
  elsevier_headers={"X-ELS-APIKey":os.environ["ELSEVIER_API_KEY"]}
  # ELSEVIER_INST_TOKEN is canonical; retain legacy ELSEVIER_INSTTOKEN for
  # backwards compatibility with older local environments.
  elsevier_insttoken=os.getenv("ELSEVIER_INST_TOKEN") or os.getenv("ELSEVIER_INSTTOKEN")
  if elsevier_insttoken:
   elsevier_headers["X-ELS-Insttoken"]=elsevier_insttoken
  out.append(cand(f"https://api.elsevier.com/content/article/doi/{quote(d,safe='')}","elsevier_article_api","elsevier_xml",9,"publisher_vor",headers=elsevier_headers))
 wc=wiley_candidate(d)
 if wc:out.append(wc)
 seen=set();return [x for x in sorted(out,key=lambda x:x["priority"]) if not ((x["url"],x["format"]) in seen or seen.add((x["url"],x["format"])))]
