import os
from pathlib import Path

import streamlit as st

from config import APP_NAME, APP_VERSION, DEFAULT_YEAR
from ui.corpus import render_corpus_builder
from ui.assessment import render_assessment
from ui.bespoke_queue import render_bespoke_queue_builder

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

openalex_key = st.text_input(
    "OpenAlex API key",
    type="password",
    help=(
        "Used for both annual corpus retrieval and DAS-assessment OpenAlex calls "
        "in this Streamlit session. The key is not written to project files."
    ),
    key="shared_openalex_api_key",
).strip()

wiley_token = st.text_input(
    "Wiley TDM token",
    type="password",
    help=(
        "Used by the existing Wiley TDM fallback for applicable Wiley-family DOI prefixes. "
        "The token is kept in this Streamlit process environment and is not written to project files."
    ),
    key="shared_wiley_tdm_token",
).strip()

if openalex_key:
    st.success("OpenAlex API key supplied for corpus retrieval and DAS assessment")
else:
    st.warning("No OpenAlex API key supplied. OpenAlex requests will use keyless access.")

if wiley_token:
    os.environ["TDM_API_TOKEN"] = wiley_token
    st.success("Wiley TDM token supplied for DAS assessment")
else:
    os.environ.pop("TDM_API_TOKEN", None)
    st.info("No Wiley TDM token supplied. Wiley TDM fallback will not be enabled.")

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
