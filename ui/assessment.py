"""Streamlit assessment controls for DAS Finder v5."""
from __future__ import annotations

from pathlib import Path
import pandas as pd
import streamlit as st

from pipeline import process_one
from openalex_diagnostics import get_all_diagnostics
from assessment.runner import get_queue_summary, run_batch, run_one
from assessment.status import RETRIEVAL_FAILED
from corpus.assessment_queue import load_queue


def _status_counts(queue, field):
    counts = {}
    for record in queue:
        value = getattr(record, field, None) or "UNKNOWN"
        counts[value] = counts.get(value, 0) + 1
    return counts


def _live_das_dataframe(queue):
    counts = _status_counts(queue, "das_status")
    preferred = ["FULL_STATEMENT_FOUND", "NOT_ASSESSED", "NO_STATEMENT_FOUND", "POSSIBLE_STATEMENT", "UNDETERMINED"]
    rows = [{"Status": s, "Records": counts.get(s, 0)} for s in preferred]
    rows += [{"Status": s, "Records": c} for s, c in sorted(counts.items()) if s not in preferred]
    return pd.DataFrame(rows)


def _undetermined_dataframe(queue):
    counts = {}
    for record in queue:
        if record.das_status != "UNDETERMINED":
            continue
        reason = getattr(record, "undetermined_reason", None) or "LEGACY_REASON_NOT_RECORDED"
        counts[reason] = counts.get(reason, 0) + 1
    order = [
        "VOR_NOT_VERIFIED",
        "RETRIEVAL_FAILED",
        "NO_RETRIEVABLE_SOURCE",
        "OTHER_INCOMPLETE_PROCESSING",
        "OTHER_INSUFFICIENT_EVIDENCE",
        "LEGACY_REASON_NOT_RECORDED",
    ]
    rows = [{"Reason": reason, "Records": counts.get(reason, 0)} for reason in order if counts.get(reason, 0)]
    rows += [{"Reason": reason, "Records": count} for reason, count in sorted(counts.items()) if reason not in order]
    return pd.DataFrame(rows, columns=["Reason", "Records"])


def _find_test_options(queue):
    return [r for r in queue if r.doi]


def render_assessment(
    year: int,
    email: str = "",
    key: str = "",
    queue_path: str | Path | None = None,
    population_label: str | None = None,
):
    queue_path = (
        Path(queue_path)
        if queue_path is not None
        else Path("data") / f"leeds_{year}_assessment_queue.csv"
    )
    st.header("DAS assessment")
    active_label = population_label or f"Annual Leeds corpus {year}"
    st.info(
        f"Active assessment population: {active_label}\n\n"
        f"Queue: {queue_path}"
    )
    if queue_path.name.startswith("bespoke_"):
        st.caption(
            "This is a separate bespoke queue. Results are not written "
            "to the annual Leeds assessment queue."
        )
    key = (key or "").strip()
    queue_widget_key = queue_path.stem

    st.subheader("OpenAlex diagnostics")
    diagnostics = get_all_diagnostics()
    for channel, title in (("corpus", "Corpus retrieval"), ("assessment", "DAS assessment metadata")):
        diag = diagnostics.get(channel) or {}
        st.markdown(f"#### {title}")
        d1,d2,d3,d4=st.columns(4)
        d1.metric("Source",diag.get("source") or "NONE")
        d2.metric("Authenticated API request","Yes" if diag.get("authenticated_request") else "No")
        d3.metric("HTTP status",diag.get("http_status") if diag.get("http_status") is not None else "-")
        d4.metric("Credits used",diag.get("credits_used") if diag.get("credits_used") is not None else "-")
        d5,d6,d7,d8=st.columns(4)
        d5.metric("Daily limit",diag.get("rate_limit") if diag.get("rate_limit") is not None else "-")
        d6.metric("Credits remaining",diag.get("rate_limit_remaining") if diag.get("rate_limit_remaining") is not None else "-")
        d7.metric("Reset (seconds)",diag.get("rate_limit_reset") if diag.get("rate_limit_reset") is not None else "-")
        extra=diag.get("records_received") if channel=="corpus" else diag.get("doi")
        d8.metric("Records received" if channel=="corpus" else "Last DOI",extra if extra not in (None,"") else "-")
        if diag.get("requests_this_run") is not None: st.caption(f"Corpus requests this run: {diag['requests_this_run']}")
        if diag.get("updated_at"): st.caption(f"Diagnostics updated: {diag['updated_at']}")
        if diag.get("source")=="CACHE": st.caption("The last metadata lookup was served from cache, so no OpenAlex API request was made.")
        if diag.get("last_error"): st.error(f"Last OpenAlex error: {diag['last_error']}")

    if not queue_path.exists():
        st.info("Build the assessment queue before running DAS analysis.")
        return

    queue=load_queue(queue_path);summary=get_queue_summary(queue_path)
    retrieval_failed_count=sum(r.retrieval_status==RETRIEVAL_FAILED for r in queue)
    st.subheader("Queue status");cols=st.columns(6)
    cols[0].metric("Population",summary.get("total",0));cols[1].metric("Assessed",summary.get("assessed",0));cols[2].metric("Not assessed",summary.get("not_assessed",0));cols[3].metric("Assessment failed",summary.get("assessment_failed",0));cols[4].metric("Retrieval failed",retrieval_failed_count);cols[5].metric("Without DOI",summary.get("without_doi",0))
    retrieval=_status_counts(queue,"retrieval_status");das=_status_counts(queue,"das_status")

    st.subheader("Assessment visualisations")
    total=len(queue);attempted=sum(r.assessment_status in {"ASSESSED","ASSESSMENT_FAILED"} for r in queue);remaining=sum(r.assessment_status=="NOT_ASSESSED" for r in queue)
    st.markdown("#### Assessment progress");st.progress(attempted/total if total else 0.0);st.caption(f"{attempted:,} / {total:,} records attempted ({attempted/total:.1%}); {remaining:,} not yet assessed." if total else "No records.")
    v1,v2=st.columns(2)
    with v1:
        st.markdown("#### DAS outcomes");st.bar_chart(_live_das_dataframe(queue).set_index("Status"),horizontal=True,height=330)
    with v2:
        st.markdown("#### Retrieval outcomes");order=["RETRIEVED","RETRIEVAL_FAILED","NO_RETRIEVABLE_SOURCE","NOT_ATTEMPTED"];rows=[{"Outcome":n,"Records":retrieval.get(n,0)} for n in order]+[{"Outcome":n,"Records":c} for n,c in retrieval.items() if n not in order];st.bar_chart(pd.DataFrame(rows).set_index("Outcome"),horizontal=True,height=330)
    v3,v4=st.columns(2)
    with v3:
        st.markdown("#### Availability mechanisms");fields=[("Openly available","openly_available"),("Available on request","available_on_request"),("Not publicly available","not_publicly_available"),("Article or supplement","contained_in_article_or_supplement"),("Supplement","contained_in_supplement"),("Code available","code_available"),("Other access","other_access"),("Supplementary material detected","supplementary_material_available")];df=pd.DataFrame([{"Mechanism":label,"Records":sum(getattr(r,field,None) is True for r in queue)} for label,field in fields]).set_index("Mechanism");st.bar_chart(df,horizontal=True,height=360);st.caption("Availability categories can overlap; bars are counts of records with each flag set to True.")
    with v4:
        st.markdown("#### Retrieval sources");counts={}
        for r in queue:
            if r.retrieval_status=="RETRIEVED":
                src=(r.retrieval_source or "UNKNOWN").strip() or "UNKNOWN";counts[src]=counts.get(src,0)+1
        if counts: st.bar_chart(pd.DataFrame([{"Source":n,"Records":c} for n,c in counts.items()]).sort_values("Records").set_index("Source"),horizontal=True,height=360)
        else: st.info("No successful retrieval sources recorded yet.")

    undetermined_df = _undetermined_dataframe(queue)
    st.markdown("#### UNDETERMINED breakdown")
    if undetermined_df.empty:
        st.info("No UNDETERMINED records are currently present.")
    else:
        u1, u2 = st.columns(2)
        with u1:
            st.bar_chart(undetermined_df.set_index("Reason"), horizontal=True, height=300)
        with u2:
            st.dataframe(undetermined_df, hide_index=True, use_container_width=True)
        legacy_count = int(undetermined_df.loc[undetermined_df["Reason"] == "LEGACY_REASON_NOT_RECORDED", "Records"].sum())
        if legacy_count:
            st.caption(f"{legacy_count:,} historical UNDETERMINED records were created before reason tracking and will remain labelled LEGACY_REASON_NOT_RECORDED unless reprocessed.")

    st.markdown("### Status tables");c1,c2=st.columns(2)
    with c1: st.markdown("#### Retrieval status");st.dataframe(pd.DataFrame(sorted(retrieval.items()),columns=["Status","Records"]),hide_index=True,use_container_width=True)
    with c2: st.markdown("#### DAS status");st.dataframe(pd.DataFrame(sorted(das.items()),columns=["Status","Records"]),hide_index=True,use_container_width=True)

    st.subheader("Test one article");options=_find_test_options(queue);by_label={f"{r.doi} | {r.title or r.openalex_id}":r for r in options};selected=st.selectbox("Article",options=list(by_label),index=None,placeholder="Choose a DOI-bearing article");force_one=st.checkbox("Force reprocess selected article",value=False);one_progress=st.empty()
    if st.button("Test selected article",disabled=not selected):
        rec=by_label[selected]
        with st.spinner("Assessing selected article..."):updated=run_one(queue_path,process_one,openalex_id=rec.openalex_id,email=email,key=key,force=force_one,progress=lambda m:one_progress.code(m),detector_version="v5-alpha-dashboard")
        st.success("Article assessment saved to queue.");st.json(updated.to_dict())

    st.subheader("Retrieval retries");st.caption("Retries only RETRIEVAL_FAILED records; successful and NOT_ASSESSED records are left untouched.");st.metric("Retrieval failures awaiting retry",retrieval_failed_count);retry_box=st.empty();r1,r2,r3=st.columns(3);retry5=r1.button("Retry next 5",disabled=retrieval_failed_count==0,key=f"retry5_{queue_widget_key}");retry10=r2.button("Retry next 10",disabled=retrieval_failed_count==0,key=f"retry10_{queue_widget_key}");retryall=r3.button("Retry all retrieval failures",disabled=retrieval_failed_count==0,key=f"retryall_{queue_widget_key}")
    if retry5 or retry10 or retryall:
        lim=5 if retry5 else 10 if retry10 else None
        with st.spinner("Retrying retrieval failures..."):result=run_batch(queue_path,process_one,limit=lim,email=email,key=key,force=True,retry_retrieval_failed=True,retry_only=True,progress=lambda m:retry_box.code(m),detector_version="v5-alpha-retrieval-retry")
        st.success(f"Retrieval retry complete: {result.get('processed_this_run',0)} records processed.");st.json(result);st.rerun()

    st.subheader("Batch assessment");st.caption("Each completed article is persisted before the next starts.")
    live_progress=st.empty();live_status=st.empty();live_undetermined=st.empty();retry_failed=st.checkbox("Include assessment failures",value=False)
    remaining=sum(r.assessment_status=="NOT_ASSESSED" for r in queue);st.info(f"{remaining:,} records are currently NOT_ASSESSED. Run remaining processes only this population.")
    b1,b2,b3=st.columns(3);run10=b1.button("Run next 10");run100=b2.button("Run next 100");run_remaining=b3.button(f"Run remaining ({remaining:,})",disabled=remaining==0,type="primary")
    if run10 or run100 or run_remaining:
        limit=10 if run10 else 100 if run100 else None;status_box=st.empty()
        def after_record(current_queue,completed_record,completed,selected_total):
            now_attempted=sum(r.assessment_status in {"ASSESSED","ASSESSMENT_FAILED"} for r in current_queue);population=len(current_queue)
            live_progress.progress(now_attempted/population if population else 0.0,text=f"Batch: {completed:,}/{selected_total:,} | Corpus: {now_attempted:,}/{population:,} attempted | Latest: {completed_record.doi or completed_record.openalex_id}")
            live_status.dataframe(_live_das_dataframe(current_queue),hide_index=True,use_container_width=True)
            current_undetermined = _undetermined_dataframe(current_queue)
            if not current_undetermined.empty:
                live_undetermined.dataframe(current_undetermined,hide_index=True,use_container_width=True)
        with st.spinner("Assessing queue records..."):
            result=run_batch(queue_path,process_one,limit=limit,email=email,key=key,retry_failed=retry_failed,progress=lambda m:status_box.code(m),after_record=after_record,detector_version="v5-alpha-dashboard")
        st.success(f"Batch complete: {result.get('processed_this_run',0)} records processed.");st.json(result);st.rerun()

    st.subheader("Queue export");st.download_button("Download current assessment queue",queue_path.read_bytes(),queue_path.name,"text/csv")
