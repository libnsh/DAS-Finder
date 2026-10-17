import hashlib,json,os
from pathlib import Path
ROOT=Path("cache_v5");META=ROOT/"metadata";CONTENT=ROOT/"content";RESULTS=ROOT/"results";LOOKUPS=ROOT/"lookups"
for p in (META,CONTENT,RESULTS,LOOKUPS):p.mkdir(parents=True,exist_ok=True)
def safe(s):return hashlib.sha256(str(s).encode()).hexdigest()
def read_json(p):
 try:return json.loads(Path(p).read_text(encoding="utf-8"))
 except Exception:return None
def write_json(p,d):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix(p.suffix+".tmp");t.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding="utf-8");os.replace(t,p)
def result_path(d):return RESULTS/f"{safe(d)}.json"
def load_result(d):return read_json(result_path(d))
def save_result(d,row):write_json(result_path(d),row)
def content_path(url,fmt):return CONTENT/f"{safe(url)}.{ {'tei_xml':'xml','pdf':'pdf','html':'html'}.get(fmt,'bin') }"
def metadata_path(d):return META/f"{safe(d)}.json"
def lookup_path(s,d):return LOOKUPS/f"{s}_{safe(d)}.json"
