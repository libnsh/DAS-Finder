import os
from pathlib import Path

import streamlit as st

from config import APP_NAME, APP_VERSION, DEFAULT_YEAR
from ui.corpus import render_corpus_builder
from ui.assessment import render_assessment
from ui.bespoke_queue import render_bespoke_queue_builder
from corpus.assessment_queue import load_queue
from local_pdf_ingest import scan_pdf_folder, activate_matches
from assessment.runner import run_one
from pipeline import process_one
import shutil
from datetime import datetime, timezone



def render_open_practices(queue_path):
    """Render independent preregistration evidence for the active queue."""
    queue_path = Path(queue_path)
    if not queue_path.exists():
        return
    queue = load_queue(queue_path)
    evaluated = [r for r in queue if r.preregistration_detected is not None]
    detected = [r for r in evaluated if r.preregistration_detected is True]
    not_evaluated = len(queue) - len(evaluated)

    st.divider()
    st.subheader("Open practices")
    st.caption(
        "Experimental preregistration evidence. This is independent of DAS status "
        "and does not contribute to DAS classification."
    )
    c1, c2, c3 = st.columns(3)
    c1.metric("Preregistration evaluated", len(evaluated))
    c2.metric("Preregistration detected", len(detected))
    c3.metric("Not evaluated", not_evaluated)

    platform_counts = {}
    for record in detected:
        platform = (record.preregistration_platform or "UNSPECIFIED").strip() or "UNSPECIFIED"
        platform_counts[platform] = platform_counts.get(platform, 0) + 1
    if platform_counts:
        import pandas as pd
        platform_df = pd.DataFrame(
            [{"Platform": k, "Records": v} for k, v in sorted(platform_counts.items())]
        )
        st.markdown("#### Preregistration platforms")
        st.bar_chart(platform_df.set_index("Platform"), horizontal=True, height=260)

    if detected:
        rows = []
        for record in detected:
            rows.append({
                "DOI": record.doi or "",
                "Title": record.title or "",
                "Platform": record.preregistration_platform or "UNSPECIFIED",
                "Evidence": record.preregistration_text or "",
                "Links": record.preregistration_links or "",
                "Method": record.preregistration_method or "",
            })
        st.markdown("#### Detected preregistration evidence")
        st.dataframe(rows, hide_index=True, use_container_width=True)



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

st.set_page_config(page_title=f"{APP_NAME} {APP_VERSION}", layout="wide")
st.title(f"{APP_NAME} {APP_VERSION}")
st.caption("Corpus-first experimental build with persistent DAS assessment queue.")

year = st.number_input(
    "Publication year",
    min_value=2000,
    max_value=2100,
    value=DEFAULT_YEAR,
    step=1,
)

st.subheader("API credentials")

# Persistent environment credentials are used automatically. Temporary values
# entered below override them for this Streamlit process only.
openalex_key = os.getenv("OPENALEX_API_KEY", "").strip()
wiley_token = os.getenv("TDM_API_TOKEN", "").strip()
springer_key = os.getenv("SPRINGER_API_KEY", "").strip()
elsevier_key = os.getenv("ELSEVIER_API_KEY", "").strip()
elsevier_insttoken = os.getenv("ELSEVIER_INST_TOKEN", "").strip()

credential_status = [
    ("OpenAlex", openalex_key),
    ("Wiley TDM", wiley_token),
    ("Springer Nature", springer_key),
    ("Elsevier API", elsevier_key),
    ("Elsevier institutional", elsevier_insttoken),
]

credential_cols = st.columns(len(credential_status))
for col, (label, value) in zip(credential_cols, credential_status):
    col.markdown(f"{'🟢' if value else '⚪'} **{label}**")
    col.caption("Available" if value else "Not configured")

with st.expander("Override API credentials"):
    override_openalex = st.text_input(
        "OpenAlex API key",
        type="password",
        key="override_openalex_api_key",
    ).strip()
    override_wiley = st.text_input(
        "Wiley TDM token",
        type="password",
        key="override_wiley_tdm_token",
    ).strip()
    override_springer = st.text_input(
        "Springer Nature Open Access API key",
        type="password",
        key="override_springer_api_key",
    ).strip()
    override_elsevier = st.text_input(
        "Elsevier API key",
        type="password",
        key="override_elsevier_api_key",
    ).strip()
    override_elsevier_inst = st.text_input(
        "Elsevier institutional token",
        type="password",
        key="override_elsevier_inst_token",
    ).strip()

openalex_key = override_openalex or openalex_key
wiley_token = override_wiley or wiley_token
springer_key = override_springer or springer_key
elsevier_key = override_elsevier or elsevier_key
elsevier_insttoken = override_elsevier_inst or elsevier_insttoken

# Keep the existing downstream environment-variable interface.
if openalex_key:
    os.environ["OPENALEX_API_KEY"] = openalex_key
else:
    os.environ.pop("OPENALEX_API_KEY", None)

if wiley_token:
    os.environ["TDM_API_TOKEN"] = wiley_token
else:
    os.environ.pop("TDM_API_TOKEN", None)

if springer_key:
    os.environ["SPRINGER_API_KEY"] = springer_key
else:
    os.environ.pop("SPRINGER_API_KEY", None)

if elsevier_key:
    os.environ["ELSEVIER_API_KEY"] = elsevier_key
else:
    os.environ.pop("ELSEVIER_API_KEY", None)

if elsevier_insttoken:
    os.environ["ELSEVIER_INST_TOKEN"] = elsevier_insttoken
else:
    os.environ.pop("ELSEVIER_INST_TOKEN", None)

population_mode = st.radio(
    "Assessment population",
    options=["Annual Leeds corpus", "Bespoke DOI queue"],
    horizontal=True,
    key="assessment_population_mode",
)

if population_mode == "Annual Leeds corpus":
    render_corpus_builder(int(year), key=openalex_key)
    st.divider()
    annual_queue = Path("data") / f"leeds_{int(year)}_assessment_queue.csv"
    render_assessment(
        int(year),
        email="N.Sheppard@leeds.ac.uk",
        key=openalex_key,
        queue_path=annual_queue,
        population_label=f"Annual Leeds corpus {int(year)}",
    )
    render_local_pdf_ingestion(annual_queue, openalex_key=openalex_key)
    render_open_practices(annual_queue)
else:
    queue_path, population_label = render_bespoke_queue_builder(
        openalex_key=openalex_key,
    )
    if queue_path:
        st.divider()
        render_assessment(
            int(year),
            email="N.Sheppard@leeds.ac.uk",
            key=openalex_key,
            queue_path=queue_path,
            population_label=population_label,
        )
        render_local_pdf_ingestion(queue_path, openalex_key=openalex_key)
        render_open_practices(queue_path)
