import pandas as pd
import streamlit as st

from corpus.openalex import fetch_corpus
from corpus.normalise import normalise_corpus
from corpus.manifest import create_manifest
from corpus.storage import save_corpus, load_saved, paths_for
from config import INSTITUTION_NAME


def _table(records):
    return pd.DataFrame([
        {
            "DOI": r.doi,
            "Title": r.title,
            "Journal": r.source_title,
            "Date": r.publication_date,
            "OA": r.is_oa,
        }
        for r in records
    ])


def render_corpus_builder(year: int, key: str = ""):
    st.subheader("Build Leeds journal article corpus")
    st.text_input("Institution", INSTITUTION_NAME, disabled=True)

    c1, c2 = st.columns(2)
    retrieve = c1.button("Retrieve from OpenAlex", type="primary")
    load = c2.button("Load saved corpus")

    if retrieve:
        if not key:
            st.warning(
                "Corpus retrieval is using keyless OpenAlex access because no shared API key was supplied."
            )
        with st.spinner("Retrieving OpenAlex corpus..."):
            result = fetch_corpus(year, key=key)
            records = normalise_corpus(result.works)
            manifest = create_manifest(
                year,
                result.query_url,
                result.expected_count,
                len(result.works),
                len(records),
                result.complete,
                result.usage,
            )
            if result.complete:
                save_corpus(year, result.works, records, manifest)
            st.session_state["corpus"] = {
                "raw": result.works,
                "records": records,
                "manifest": manifest,
                "error": result.error,
            }
        st.rerun()

    elif load:
        saved = load_saved(year)
        if not saved:
            st.warning("No complete saved corpus exists for this year.")
        else:
            records = normalise_corpus(saved["raw"])
            st.session_state["corpus"] = {
                "raw": saved["raw"],
                "records": records,
                "manifest": saved["manifest"],
                "error": None,
            }
            st.rerun()

    corpus = st.session_state.get("corpus")
    if not corpus or corpus["manifest"].get("publication_year") != year:
        return

    manifest = corpus["manifest"]
    records = corpus["records"]

    if not manifest.get("complete"):
        st.error(
            "Corpus retrieval is incomplete. It has not been saved as a complete corpus."
        )
        if corpus.get("error"):
            st.code(corpus["error"])

    st.markdown("### Corpus summary")
    cols = st.columns(5)
    cols[0].metric("OpenAlex count", manifest.get("openalex_count") or 0)
    cols[1].metric("Retrieved", manifest.get("retrieved_count") or 0)
    cols[2].metric("With DOI", sum(bool(r.doi) for r in records))
    cols[3].metric("Without DOI", sum(not r.doi for r in records))
    cols[4].metric("Open access", sum(r.is_oa is True for r in records))

    st.markdown("### Underlying OpenAlex query")
    st.code(manifest["query_url"])
    st.link_button("Open query", manifest["query_url"])

    st.markdown("### Corpus preview")
    st.dataframe(_table(records), use_container_width=True, hide_index=True)

    if manifest.get("complete"):
        paths = paths_for(year)
        d1, d2, d3 = st.columns(3)
        d1.download_button(
            "Download corpus CSV", paths["csv"].read_bytes(), paths["csv"].name, "text/csv"
        )
        d2.download_button(
            "Download manifest JSON",
            paths["manifest"].read_bytes(),
            paths["manifest"].name,
            "application/json",
        )
        d3.download_button(
            "Download raw OpenAlex JSON",
            paths["raw"].read_bytes(),
            paths["raw"].name,
            "application/json",
        )
