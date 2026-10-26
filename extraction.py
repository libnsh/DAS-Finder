import io,gzip,re
from xml.etree import ElementTree as ET
from bs4 import BeautifulSoup
from pypdf import PdfReader
from models import Block,Document
from detection import HEADINGS,heading_match,reconstructed_heading,stop_match,strip_prefix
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
INLINE_SECTION_LABELS = sorted(
    set(HEADINGS)
    | set(STOP_LABELS)
    | {
        "supplementary material",
        "funding statement",
        "competing interest",
        "ethical standards",
    },
    key=len,
    reverse=True,
)
INLINE_SECTION_RE = re.compile(
    r"(?i)(?:^|(?<=[.!?])\s+)"
    r"(?P<label>" + "|".join(re.escape(x) for x in INLINE_SECTION_LABELS) + r")"
    r"\s*[.:–—|]\s*"
)


def split_embedded_sections(t):
    """Split publisher end-matter labels embedded in a flattened PDF paragraph.

    Some PDFs expose an entire page as one physical line, for example:
    ``... Supplementary material. ... Data availability statement. ...
    Author contributions. ...``.  Requiring sentence-boundary punctuation and
    a controlled label prevents generic prose from becoming a heading.
    """
    t = clean(t)
    matches = list(INLINE_SECTION_RE.finditer(t))
    if not matches:
        return None

    blocks = []
    prefix = clean(t[: matches[0].start()])
    if prefix:
        blocks.append(Block("paragraph", prefix))

    for index, match in enumerate(matches):
        label = clean(match.group("label"))
        heading = reconstructed_heading(label) or label
        blocks.append(Block("heading", heading))

        content_start = match.end()
        content_end = matches[index + 1].start() if index + 1 < len(matches) else len(t)
        content = clean(t[content_start:content_end])
        if content:
            blocks.append(Block("paragraph", content))

    return blocks


def split(t):
 t=clean(t)
 embedded=split_embedded_sections(t)
 if embedded:return embedded
 hit=label_at_start(t)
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
def elsevier_document(c):
    """Convert Elsevier full-text XML into ordered DAS Finder blocks."""
    if c[:2]==b"\x1f\x8b":c=gzip.decompress(c)
    root=ET.fromstring(c)
    def local(e):return e.tag.rsplit("}",1)[-1]
    def textof(e):return clean(" ".join(e.itertext()))
    bs=[]
    skip={"bibliography","reference","references","ref-list","bib-reference","figure","table"}
    heading_names={"section-title","title"}
    paragraph_names={"para","simple-para","note-para"}
    def walk(parent):
        for e in list(parent):
            name=local(e)
            if name in skip:continue
            if name in heading_names:
                t=textof(e)
                if t:bs.append(Block("heading",(label_at_start(t) or (t,""))[0]))
            elif name in paragraph_names:
                t=textof(e)
                if t:bs.extend(split(t))
            else:walk(e)
    walk(root)
    return Document(bs,"elsevier_xml",sum(len(x.text) for x in bs))
def jats_document(c):
    """Convert JATS body + relevant back matter into ordered DAS Finder blocks."""
    if c[:2]==b"\x1f\x8b":c=gzip.decompress(c)
    root=ET.fromstring(c)
    def local(e):return e.tag.rsplit("}",1)[-1]
    def textof(e):return clean(" ".join(e.itertext()))
    article=root if local(root)=="article" else next((e for e in root.iter() if local(e)=="article"),root)
    bs=[]
    skip={"ref-list","element-citation","mixed-citation","table-wrap","fig"}
    def walk(parent):
        for e in list(parent):
            name=local(e)
            if name in skip:continue
            if name=="sec":
                title=next((x for x in list(e) if local(x)=="title"),None)
                if title is not None:
                    t=textof(title)
                    if t:bs.append(Block("heading",(label_at_start(t) or (t,""))[0]))
                for child in list(e):
                    if child is title:continue
                    if local(child)=="p":
                        t=textof(child)
                        if t:bs.extend(split(t))
                    else:walk(child)
            elif name=="p":
                t=textof(e)
                if t:bs.extend(split(t))
            elif name not in {"title"}:walk(e)
    # Nature/Springer JATS may place Data availability in <back>, not <body>.
    containers=[e for e in list(article) if local(e) in {"body","back"}]
    if not containers:containers=[article]
    for container in containers:walk(container)
    return Document(bs,"jats_xml",sum(len(x.text) for x in bs))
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
