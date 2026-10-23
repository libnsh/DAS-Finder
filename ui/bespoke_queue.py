"""Streamlit controls for creating/selecting bespoke DOI queues."""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from corpus.assessment_queue import (
    build_bespoke_assessment_queue,
    parse_bespoke_doi_csv,
    safe_queue_slug,
)

DATA_DIR = Path("data")
NONE = "(none)"


def _guess(columns, candidates):
    lowered = {column.lower(): column for column in columns}
    for candidate in candidates:
        if candidate.lower() in lowered:
            return lowered[candidate.lower()]
    return columns[0] if columns else None


def render_bespoke_queue_builder(openalex_key: str = "") -> tuple[Path | None, str | None]:
    del openalex_key  # Metadata is resolved by the existing assessment pipeline.
    st.header("Bespoke DOI queue")

    existing = sorted(DATA_DIR.glob("bespoke_*_assessment_queue.csv"))
    existing_by_name = {path.stem: path for path in existing}
    selected_existing = st.selectbox(
        "Existing bespoke queues",
        options=[NONE, *existing_by_name],
        key="existing_bespoke_queue",
    )
    if selected_existing != NONE:
        path = existing_by_name[selected_existing]
        st.success(f"Selected existing queue: {path}")
        return path, selected_existing

    uploaded = st.file_uploader(
        "Upload DOI CSV",
        type=["csv"],
        key="bespoke_doi_csv",
    )
    if uploaded is None:
        st.info("Upload a CSV containing at least one DOI column.")
        return None, None

    raw = uploaded.getvalue()
    try:
        preview = pd.read_csv(uploaded)
    except Exception as exc:
        st.error(f"Could not read CSV: {exc}")
        return None, None

    st.metric("Uploaded rows", len(preview))
    st.dataframe(preview.head(10), hide_index=True, use_container_width=True)
    columns = list(preview.columns)
    doi_guess = _guess(columns, ["doi", "DOI", "digital_object_identifier"])
    doi_column = st.selectbox(
        "DOI column",
        options=columns,
        index=columns.index(doi_guess) if doi_guess in columns else 0,
    )
    optional_columns = [NONE, *columns]
    title_guess = _guess(columns, ["title", "article_title"])
    group_guess = _guess(columns, ["school", "group", "department", "faculty"])
    dataset_guess = _guess(columns, ["Associated dataset [link]", "associated dataset [link]", "associated_dataset_link"])
    title_column = st.selectbox(
        "Title column (optional)",
        options=optional_columns,
        index=optional_columns.index(title_guess) if title_guess in columns else 0,
    )
    group_column = st.selectbox(
        "Group / School column (optional)",
        options=optional_columns,
        index=optional_columns.index(group_guess) if group_guess in columns else 0,
    )
    associated_dataset_column = st.selectbox(
        "Associated dataset column (optional)",
        options=optional_columns,
        index=optional_columns.index(dataset_guess) if dataset_guess in columns else 0,
    )
    population_name = st.text_input(
        "Queue name",
        placeholder="school_environment_2025",
    ).strip()

    try:
        parsed = parse_bespoke_doi_csv(
            raw,
            doi_column=doi_column,
            title_column=None if title_column == NONE else title_column,
            group_column=None if group_column == NONE else group_column,
            associated_dataset_column=None if associated_dataset_column == NONE else associated_dataset_column,
        )
    except Exception as exc:
        st.error(f"Validation failed: {exc}")
        return None, None

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Input rows", parsed["input_rows"])
    m2.metric("Unique valid DOIs", parsed["unique_dois"])
    m3.metric("Duplicates", len(parsed["duplicates"]))
    m4.metric("Invalid rows", len(parsed["invalid_rows"]))

    if parsed["duplicates"]:
        st.warning(f"Duplicate DOI rows: {parsed['duplicates'][:20]}")
    if parsed["invalid_rows"]:
        st.warning(f"Invalid/blank DOI row numbers: {parsed['invalid_rows'][:20]}")

    output_path = None
    if population_name:
        output_path = DATA_DIR / f"bespoke_{safe_queue_slug(population_name)}_assessment_queue.csv"
        st.code(str(output_path))
    overwrite = st.checkbox("Overwrite existing queue with this name", value=False)

    if st.button(
        "Build bespoke queue",
        type="primary",
        disabled=not population_name or not parsed["records"],
    ):
        try:
            queue = build_bespoke_assessment_queue(
                parsed["records"],
                population_name=population_name,
                output_path=output_path,
                overwrite=overwrite,
            )
        except Exception as exc:
            st.error(f"Queue build failed: {exc}")
            return None, None
        st.session_state["active_queue_path"] = str(output_path)
        st.success(f"Built {len(queue):,}-record bespoke queue: {output_path}")
        st.rerun()

    active = st.session_state.get("active_queue_path")
    if active:
        active_path = Path(active)
        if active_path.exists() and active_path.name.startswith("bespoke_"):
            return active_path, active_path.stem
    return None, None
