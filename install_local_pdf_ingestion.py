"""Install local-folder batch PDF ingestion into the current DAS Finder checkout.

Run once from the repository root:
    python install_local_pdf_ingestion.py

The installer is idempotent, creates .before_local_pdf backup files, and patches
app.py, retrieval.py and fulltext.py. local_pdf_ingest.py must be beside it.
"""
from __future__ import annotations

import shutil
from pathlib import Path

ROOT = Path.cwd()


def backup(path: Path) -> None:
    target = path.with_name(path.name + ".before_local_pdf")
    if path.exists() and not target.exists():
        shutil.copy2(path, target)


def replace_once(text: str, old: str, new: str, label: str) -> str:
    if new in text:
        return text
    if old not in text:
        raise SystemExit(f"Could not find {label}; no partial patch was written.")
    return text.replace(old, new, 1)


module_source = Path(__file__).with_name("local_pdf_ingest.py")
if not module_source.exists():
    raise SystemExit("local_pdf_ingest.py must be beside this installer")
module_target = ROOT / "local_pdf_ingest.py"
if module_source.resolve() != module_target.resolve():
    shutil.copy2(module_source, module_target)

# retrieval.py: prepend exact local match before network candidates.
p = ROOT / "retrieval.py"
backup(p)
s = p.read_text(encoding="utf-8")
if "from local_pdf_ingest import local_pdf_candidate" not in s:
    anchor = "from wiley_tdm_fallback import candidate as wiley_candidate\n"
    s = replace_once(s, anchor, anchor + "from local_pdf_ingest import local_pdf_candidate\n", "retrieval import anchor")
if "lc=local_pdf_candidate(d)" not in s:
    s = replace_once(s, " out=[]\n", " out=[]\n lc=local_pdf_candidate(d)\n if lc:out.append(lc)\n", "all_candidates out initialisation")
p.write_text(s, encoding="utf-8")

# fulltext.py: read file:// PDFs directly; do not copy publisher PDFs into cache.
p = ROOT / "fulltext.py"
backup(p)
s = p.read_text(encoding="utf-8")
if "from pathlib import Path" not in s:
    s = replace_once(s, "import requests\n", "import requests\nfrom pathlib import Path\n", "fulltext requests import")
if "unquote,urlparse" not in s.replace(" ", ""):
    s = s.replace("from urllib.parse import urljoin", "from urllib.parse import urljoin, unquote, urlparse")
old = "  if hit:data=p.read_bytes()\n  else:\n"
new = "  if c.get('source')=='local_pdf':\n   local_path=Path(unquote(urlparse(url).path))\n   if not local_path.exists():raise FileNotFoundError(local_path)\n   data=local_path.read_bytes();hit=False;base['cache_hit']=False;base['url']=url\n  elif hit:data=p.read_bytes()\n  else:\n"
s = replace_once(s, old, new, "fulltext cache branch")
p.write_text(s, encoding="utf-8")

# app.py: add dashboard intake and call it for either active queue.
p = ROOT / "app.py"
backup(p)
s = p.read_text(encoding="utf-8")
imports = (
    "from local_pdf_ingest import scan_pdf_folder, activate_matches\n"
    "from assessment.runner import run_one\n"
    "from pipeline import process_one\n"
    "import shutil\n"
    "from datetime import datetime, timezone\n"
)
if "from local_pdf_ingest import scan_pdf_folder" not in s:
    s = replace_once(s, "from corpus.assessment_queue import load_queue\n", "from corpus.assessment_queue import load_queue\n" + imports, "app import anchor")

function = r'''

def render_local_pdf_ingestion(queue_path, *, openalex_key=""):
    """Scan a local/OneDrive-synced folder and force-run exact DOI matches."""
    queue_path = Path(queue_path)
    if not queue_path.exists():
        return
    st.divider()
    st.subheader("Local PDF intake")
    st.caption(
        "Batch-ingest locally available publisher PDFs. Matching is exact DOI only; "
        "unmatched, ambiguous and duplicate files are never assessed automatically."
    )
    widget_key = str(queue_path.resolve()).replace("\\", "_").replace(":", "_")
    folder = st.text_input(
        "PDF folder",
        value=os.getenv("LOCAL_PDF_FOLDER", ""),
        help="A local directory, including a OneDrive folder synced to this computer.",
        key=f"local_pdf_folder_{widget_key}",
    ).strip()
    recursive = st.checkbox("Include subfolders", value=False, key=f"local_pdf_recursive_{widget_key}")
    state_key = f"local_pdf_scan_{widget_key}"
    if st.button("Scan PDF folder", disabled=not folder, key=f"local_pdf_scan_button_{widget_key}"):
        try:
            queue = load_queue(queue_path)
            matches = scan_pdf_folder(folder, [r.doi for r in queue if r.doi], recursive=recursive)
            activate_matches(matches, folder)
            st.session_state[state_key] = [m.row() for m in matches]
        except Exception as exc:
            st.error(f"PDF scan failed: {type(exc).__name__}: {exc}")

    rows = st.session_state.get(state_key, [])
    if not rows:
        return
    # Reactivate the exact mapping on every Streamlit rerun.
    from local_pdf_ingest import PdfMatch
    matches = [PdfMatch(**row) for row in rows]
    index = activate_matches(matches, folder)
    counts = {name: sum(m.status == name for m in matches) for name in ("MATCHED", "UNMATCHED", "AMBIGUOUS", "DUPLICATE")}
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Matched", counts["MATCHED"])
    c2.metric("Unmatched", counts["UNMATCHED"])
    c3.metric("Ambiguous", counts["AMBIGUOUS"])
    c4.metric("Duplicate", counts["DUPLICATE"])
    st.dataframe([m.row() for m in matches], hide_index=True, use_container_width=True)

    if st.button("Force-assess matched PDFs", disabled=not index, key=f"local_pdf_run_{widget_key}"):
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        backup_path = queue_path.with_name(f"{queue_path.stem}.before_local_pdf_{stamp}{queue_path.suffix}")
        shutil.copy2(queue_path, backup_path)
        progress_bar = st.progress(0)
        status = st.empty()
        failures = []
        dois = list(index)
        for position, doi in enumerate(dois, start=1):
            status.write(f"{position}/{len(dois)} {doi}")
            try:
                run_one(
                    queue_path,
                    process_one,
                    doi=doi,
                    key=openalex_key,
                    email="N.Sheppard@leeds.ac.uk",
                    force=True,
                )
            except Exception as exc:
                failures.append(f"{doi}: {type(exc).__name__}: {exc}")
            progress_bar.progress(position / len(dois))
        if failures:
            st.warning("Completed with failures:\n" + "\n".join(failures))
        else:
            st.success(f"Assessed {len(dois)} matched PDFs. Backup: {backup_path.name}")
        st.rerun()
'''
if "def render_local_pdf_ingestion(" not in s:
    anchor = "st.set_page_config("
    if anchor not in s:
        raise SystemExit("Could not find st.set_page_config app anchor")
    s = s.replace(anchor, function + "\n" + anchor, 1)

annual_call = "    render_open_practices(annual_queue)"
if "    render_local_pdf_ingestion(annual_queue, openalex_key=openalex_key)" not in s:
    s = replace_once(s, annual_call, "    render_local_pdf_ingestion(annual_queue, openalex_key=openalex_key)\n" + annual_call, "annual queue renderer")

# Insert after the bespoke render_assessment call, before an existing open-practices call or at EOF.
bespoke_marker = "            population_label=population_label,\n        )"
bespoke_add = bespoke_marker + "\n        render_local_pdf_ingestion(queue_path, openalex_key=openalex_key)"
if "        render_local_pdf_ingestion(queue_path, openalex_key=openalex_key)" not in s:
    if bespoke_marker not in s:
        raise SystemExit("Could not find bespoke render_assessment block")
    # Use last occurrence because annual/bespoke signatures are similar.
    pos = s.rfind(bespoke_marker)
    s = s[:pos] + bespoke_add + s[pos + len(bespoke_marker):]
p.write_text(s, encoding="utf-8")

print("Installed local-folder PDF ingestion.")
print("Changed: app.py, retrieval.py, fulltext.py")
print("Added: local_pdf_ingest.py")
print("Backups: *.before_local_pdf")
