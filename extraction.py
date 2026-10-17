import io,gzip,re
from bs4 import BeautifulSoup
from pypdf import PdfReader
from models import Block,Document
from detection import heading_match,reconstructed_heading,stop_match,strip_prefix
STOP_LABELS=["references","bibliography","peer review","peer review history","funding","acknowledgements","acknowledgments","author contributions","authors contributions","competing interests","conflict of interest","conflicts of interest","ethics statement","declarations","ethics","orcid"]
def clean(s):return re.sub(r"\s+"," ",re.sub(r"(?<=\w)-\s+(?=[a-z])","",s or "")).strip()
def label_at_start(t):
 raw=strip_prefix(clean(t));h=reconstructed_heading(raw)
 if h:return h,""
 # A controlled heading may share a physical PDF/HTML line with its statement.
 # Require explicit punctuation after the heading to avoid matching prose.
 from detection import HEADINGS
 for candidate in sorted(HEADINGS,key=len,reverse=True):
  m=re.match(r"(?i)^"+re.escape(candidate)+r"\s*[:–—|]\s*(.+)$",raw)
  if m:return candidate,m.group(1).strip()
 for x in STOP_LABELS:
  if raw.lower().rstrip(":") == x:return x,""
 return None
def split(t):
 t=clean(t);hit=label_at_start(t)
 if hit:
  h,rest=hit;return [Block("heading",h)]+([Block("paragraph",rest)] if rest else [])
 return [Block("paragraph",t)] if t else []
def tei_document(c):
 if c[:2]==b"\x1f\x8b":c=gzip.decompress(c)
 s=BeautifulSoup(c,"xml");bs=[]
 for e in s.find_all(["head","title","p"]):
  if e.find_parent(["listBibl","ref-list"]):continue
  t=clean(e.get_text(" ",strip=True))
  if not t:continue
  if e.name in ("head","title"):bs.append(Block("heading",(label_at_start(t) or (t,""))[0]))
  else:bs.extend(split(t))
 return Document(bs,"tei_xml",sum(len(x.text) for x in bs))
def html_document(c):
 s=BeautifulSoup(c,"lxml")
 for x in s(["script","style","nav","footer","header","aside"]):x.decompose()
 root=max(s.find_all(["article","main","body"]),key=lambda x:len(x.get_text(" ",strip=True)),default=s);bs=[]
 for e in root.find_all(["h1","h2","h3","h4","h5","h6","p"]):
  t=clean(e.get_text(" ",strip=True))
  if not t:continue
  if e.name.startswith("h"):bs.append(Block("heading",(label_at_start(t) or (t,""))[0]))
  else:bs.extend(split(t))
 return Document(bs,"html",sum(len(x.text) for x in bs))
def pdf_document(c):
 bs=[]
 for p in PdfReader(io.BytesIO(c)).pages:
  lines=[clean(x) for x in (p.extract_text() or "").splitlines()]
  lines=[x for x in lines if x]
  buf=[];i=0
  def flush():
   if buf:bs.extend(split(" ".join(buf)));buf.clear()
  while i<len(lines):
   # Try one, two and three physical lines. This reconstructs headings split by
   # PDF layout, including "Code and data availabil-" / "ity".
   hit=None;used=0
   for n in (1,2,3):
    if i+n>len(lines):continue
    joined=" ".join(lines[i:i+n])
    joined=re.sub(r"(?<=[A-Za-z])-\s+(?=[a-z])","",joined)
    h=reconstructed_heading(joined)
    if h:hit=(h,joined);used=n;break
   if hit:
    flush();bs.append(Block("heading",hit[0]));i+=used;continue
   # Also split a controlled heading at the start of a line followed by text.
   one=label_at_start(lines[i])
   if one:
    flush();h,rest=one;bs.append(Block("heading",h))
    if rest:bs.append(Block("paragraph",rest))
   else:buf.append(lines[i])
   i+=1
  flush()
 return Document(bs,"pdf",sum(len(x.text) for x in bs))

