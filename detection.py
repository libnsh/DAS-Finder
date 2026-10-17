import re
from models import Detection
HEADINGS=["data, materials, and software availability","data materials and software availability","data availability statement", "research data","data availability","data access statement","availability of data and materials","availability of data","availability statement","data and code availability","code and data availability","data and code availability statement","code and data availability statement","code availability","code availability statement","data and software availability","software and data availability","data and materials availability","data sharing statement","resource availability","research data availability"]
STOP={"references","bibliography","peer review","peer review history","funding","acknowledgements","acknowledgments","author contributions","authors contributions","competing interests","conflict of interest","conflicts of interest","ethics statement","declarations","ethics","orcid"}
def canon(s):return re.sub(r"[^a-z0-9]+"," ",(s or "").lower()).strip()
def compact(s):return re.sub(r"[^a-z0-9]+","",(s or "").lower())
def strip_prefix(s):return re.sub(r"(?i)^\s*(?:section\s+)?\d+(?:\.\d+)*\s*[:.)-]?\s*","",s or "").strip()
def heading_match(s):
 # Exact controlled matching after removal of numbering and PDF typography.
 c=compact(strip_prefix(s).rstrip(":.-–—|"))
 return next((h for h in HEADINGS if c==compact(h)),None)

def reconstructed_heading(s):
 """Return a controlled heading from a short, damaged PDF/XML heading string."""
 raw=strip_prefix(s or "").strip(" :.-–—|")
 if not raw or len(raw)>120:return None
 h=heading_match(raw)
 if h:return h
 # Repair common extraction damage: soft hyphens, line-end hyphenation, OCR spacing.
 repaired=re.sub(r"­", "", raw)
 repaired=re.sub(r"(?<=[A-Za-z])-\s*(?=[a-z])", "", repaired)
 repaired=re.sub(r"\s+", " ", repaired).strip()
 return heading_match(repaired)
def stop_match(s):return canon(strip_prefix(s).rstrip(":")) in {canon(x) for x in STOP}
PROP=[r"\b(?:the\s+)?data\s+(?:presented|generated|created|collected|used|analysed|analyzed|supporting|underlying)\s+(?:in|during|for|by|from)\s+(?:this|the current|our)\s+(?:study|article|work|research|manuscript)\b[^.\n]{0,240}\b(?:available|accessible|deposited|archived|included|provided)\b",r"\b(?:the\s+)?data\s+that\s+support(?:s)?\s+the\s+findings\s+of\s+this\s+study\b[^.\n]{0,240}\b(?:available|accessible|deposited|archived|included|provided)\b",r"\b(?:data(?!\s+(?:analysis|processing|extraction|sequencing|preparation|collection|interpretation)\b)|datasets?|source code|model code)\b[^.\n]{0,120}\b(?:are|is|were|was|will be|can be|may be|have been|has been)\s+(?:openly\s+)?(?:available|accessible|deposited|archived|included|provided)\s+(?:at|from|in|via|upon|on|through|within)\b",r"\b(?:data|datasets?)\b[^.\n]{0,100}\bavailable\s+from\s+(?:the\s+)?(?:authors?|corresponding author)\b[^.\n]{0,100}\b(?:on|upon)\s+(?:reasonable\s+)?request\b",r"\b(?:data|datasets?)\s+(?:are|is|may be)\s+not\s+publicly\s+available\b",r"\bdata sharing\s+(?:is\s+)?not applicable\b",r"\bno\s+(?:new\s+)?(?:data|datasets?)\s+(?:were|was)\s+(?:generated|created|collected|analysed|analyzed)\b"]
def proposition(s):return any(re.search(p,s or "",re.I|re.S) for p in PROP)
def priority(h):
 h=canon(h)
 if h in {"data availability","data availability statement"}:return 100
 if "data and code" in h or "code and data" in h:return 95
 if h in {"availability statement","availability of data","availability of data and materials"}:return 90
 if "code availability" in h:return 40
 return 80
def detect(doc):
 phrase=False;c=[];rej=[]
 for i,b in enumerate(doc.blocks):
  t=b.text or "";phrase|=bool(re.search(r"(?i)data availability|availability statement|availability of data|data sharing|data access",t));h=heading_match(t) if b.kind=="heading" else None
  if not h:continue
  parts=[]
  for n in doc.blocks[i+1:]:
   if n.kind=="heading" or heading_match(n.text) or stop_match(n.text):break
   parts.append(n.text)
   if sum(map(len,parts))>3000:break
  st="\n\n".join(parts).strip()
  if not st:continue
  if h=="availability statement" and not proposition(st):rej.append("availability statement: proposition not validated");continue
  c.append((h,st,"structured_or_reconstructed_heading"))
 if c:
  h,t,m=max(c,key=lambda x:(priority(x[0]),proposition(x[1]),-len(x[1])));return Detection("FULL_STATEMENT_FOUND",True,h,t,m,len(c)," | ".join(x[0] for x in c),rejected_candidates=" | ".join(rej),contains_data_availability_phrase=phrase)
 f=[b.text for b in doc.blocks if b.kind=="paragraph" and proposition(b.text)]
 if f:return Detection("POSSIBLE_STATEMENT",True,text=min(f,key=len),method="validated_proposition",candidate_count=len(f),fallback_candidates=" | ".join(f[:4]),contains_data_availability_phrase=phrase)
 return Detection(rejected_candidates=" | ".join(rej),rejection_reason="No explicit DAS heading or validated article-specific availability proposition",contains_data_availability_phrase=phrase)
