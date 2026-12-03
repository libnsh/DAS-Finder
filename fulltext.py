import requests
from pathlib import Path
from bs4 import BeautifulSoup
from urllib.parse import urljoin, unquote, urlparse
from cache_store import content_path
from extraction import pdf_document, tei_document, jats_document, elsevier_document, html_document
from http_client import CLIENT, DEFAULT_TIMEOUT
from publication_type import extract_publication_type
H={'User-Agent':'DASFinder/4.0-experimental','Accept':'text/html,application/xml,application/pdf;q=.9,*/*;q=.5'}
SUPPLEMENT_TERMS=('data supplement','supplementary data','supporting data')

def publication_type_evidence(data, fmt):
 if fmt not in {'html','jats_xml','elsevier_xml'}:return extract_publication_type()
 try:
  parser='xml' if fmt in {'jats_xml','elsevier_xml'} else 'lxml';soup=BeautifulSoup(data,parser)
  article=soup.find('article');jats_article_type=article.get('article-type') if article else None
  jats_subjects=[x.get_text(' ',strip=True) for x in soup.find_all('subject')]
  publisher_meta={}
  for meta in soup.find_all('meta'):
   key=meta.get('name') or meta.get('property');value=meta.get('content')
   if key and value:
    old=publisher_meta.get(key)
    if old is None:publisher_meta[key]=value
    elif isinstance(old,list):old.append(value)
    else:publisher_meta[key]=[old,value]
  jsonld=[]
  visible_labels=[]
  if fmt=='html':
   import json
   from publication_type import evidence_from_visible_label
   for script in soup.find_all('script',attrs={'type':'application/ld+json'}):
    try:jsonld.append(json.loads(script.string or script.get_text() or ''))
    except Exception:continue
   # Restrict visible-label inspection to compact, non-link containers.
   # Never scan arbitrary article prose or anchors/navigation text.
   for element in soup.find_all(['div','span','p']):
    if element.find_parent('a') is not None:continue
    text=' '.join(element.stripped_strings).strip()
    if not text or len(text)>100:continue
    item=evidence_from_visible_label(text)
    if item:visible_labels.append(item)
  result=extract_publication_type(jats_article_type=jats_article_type,jats_subjects=jats_subjects,publisher_meta=publisher_meta,jsonld=jsonld)
  if visible_labels:
   from publication_type import choose_publication_type
   structured=[]
   if result.raw_type:
    from publication_type import PublicationTypeEvidence
    structured.append(PublicationTypeEvidence(result.raw_type,result.normalised_type,result.source,result.evidence,result.confidence))
   return choose_publication_type(structured+visible_labels)
  return result
 except Exception:return extract_publication_type()
def supplement_evidence(data,fmt,base_url=''):
 if fmt not in {'html','tei_xml','jats_xml','elsevier_xml'}:return False,[],[]
 try:
  parser='xml' if fmt in {'tei_xml','jats_xml','elsevier_xml'} else 'lxml';soup=BeautifulSoup(data,parser);links,labels=[],[]
  for a in soup.find_all('a',href=True):
   label=' '.join(a.stripped_strings).strip();parent_text=a.parent.get_text(' ',strip=True) if a.parent else label;context=' '.join(parent_text.split());searchable=f'{label} {context}'.lower()
   if any(term in searchable for term in SUPPLEMENT_TERMS):
    href=urljoin(base_url,a.get('href'))
    if href and href not in links:links.append(href)
    if label and label not in labels:labels.append(label)
  return bool(links or labels),links,labels
 except Exception:return False,[],[]


# Strong indicators that an HTML representation is an access/article shell
# rather than the substantive full text. Requiring multiple markers avoids
# treating a single generic phrase as conclusive.
ACCESS_SHELL_MARKERS = (
    "click the button below for the full-text content",
    "loading institutional access options",
    "access options",
    "view purchase options",
    "access personal subscriptions",
)


def _fulltext_complete(document):
    """Conservatively reject obvious publisher access shells.

    Do not use a simple character-count threshold: legitimate articles may be
    short. A representation is considered incomplete when at least two strong
    access-shell markers occur in the extracted text.
    """
    text = "\n".join(
        str(getattr(block, "text", "") or "")
        for block in getattr(document, "blocks", [])
    ).lower()
    marker_count = sum(marker in text for marker in ACCESS_SHELL_MARKERS)
    return marker_count < 2

def retrieve_source(c,key=''):
 url=c['url'];fmt=c['format'];p=content_path(url,fmt);hit=p.exists();base={'document':None,'source':c['source'],'format':fmt,'url':c.get('provenance_url') or url,'error':'','http_status':None,'failure_class':'','cache_hit':hit,'article_like':False,'fulltext_complete':False,'supplementary_material_available':False,'supplementary_material_links':[],'supplementary_material_labels':[],'publisher_type_raw':None,'publisher_type_normalised':None,'publisher_type_source':None,'publisher_type_evidence':None,'publisher_type_confidence':None,'publisher_type_conflict':False}
 try:
  if c.get('source')=='local_pdf':
   local_path=Path(unquote(urlparse(url).path).lstrip("/"))
   if not local_path.exists():raise FileNotFoundError(local_path)
   data=local_path.read_bytes();hit=False;base['cache_hit']=False;base['url']=url
  elif hit:data=p.read_bytes()
  else:
   h=dict(H);h.update(c.get('headers') or {});params={'api_key':key} if key and 'content.openalex.org' in url else None
   r=CLIENT.get(url,headers=h,params=params,timeout=DEFAULT_TIMEOUT,allow_redirects=True);data=r.content;base['url']=c.get('provenance_url') or r.url
   if len(data)>200:p.write_bytes(data)
  if data[:4]==b'%PDF':fmt='pdf'
  elif data[:2]==b'\x1f\x8b' or data.lstrip().startswith(b'<?xml'):
   # Respect an explicit JATS candidate; otherwise retain legacy TEI handling.
   fmt=c.get('format') if c.get('format') in {'jats_xml','elsevier_xml'} else 'tei_xml'
  supp,supp_links,supp_labels=supplement_evidence(data,fmt,base['url']);base.update(supplementary_material_available=supp,supplementary_material_links=supp_links,supplementary_material_labels=supp_labels)
  pub_type=publication_type_evidence(data,fmt);base.update(publisher_type_raw=pub_type.raw_type,publisher_type_normalised=pub_type.normalised_type,publisher_type_source=pub_type.source,publisher_type_evidence=pub_type.evidence,publisher_type_confidence=pub_type.confidence,publisher_type_conflict=pub_type.conflict)
  doc=pdf_document(data) if fmt=='pdf' else jats_document(data) if fmt=='jats_xml' else elsevier_document(data) if fmt=='elsevier_xml' else tei_document(data) if fmt=='tei_xml' else html_document(data)
  if doc.raw_characters<500:raise ValueError('too little structured text')
  base.update(document=doc,format=fmt,article_like=True,fulltext_complete=_fulltext_complete(doc));return base
 except requests.exceptions.Timeout as exc:base.update(error=f'{type(exc).__name__}: {exc}',failure_class='RETRIEVAL_TIMEOUT');return base
 except requests.exceptions.ConnectionError as exc:base.update(error=f'{type(exc).__name__}: {exc}',failure_class='CONNECTION_FAILED');return base
 except requests.HTTPError as exc:
  status=exc.response.status_code if exc.response is not None else None;base.update(error=str(exc),http_status=status,failure_class={403:'PUBLISHER_BLOCKED_403',404:'LOCATION_NOT_FOUND_404',429:'RATE_LIMITED'}.get(status,'HTTP_RETRIEVAL_ERROR'));return base
 except requests.exceptions.RequestException as exc:base.update(error=f'{type(exc).__name__}: {exc}',failure_class='HTTP_RETRIEVAL_ERROR');return base
 except Exception as exc:base.update(error=f'{type(exc).__name__}: {exc}',failure_class='CONTENT_RETRIEVAL_FAILED');return base

