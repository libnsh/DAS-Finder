import json
from cache_store import load_result, save_result
from detection import detect
from fulltext import retrieve_source
from metadata_guard import is_metadata_only_html
from models import Result
from openalex_client import get_work, normalize_doi
from retrieval import all_candidates, authoritative_negative
from statement_classifier import classify

NON_AUTHORITATIVE_AUTHORITIES = {
    "discovery", "repository_copy", "trusted_archive",
    "accepted_manuscript", "submitted_manuscript",
}

def should_continue_discovery(candidate, analysis, detection):
    authority = str(candidate.get("authority") or "discovery")
    non_authoritative = bool(candidate.get("repository")) or authority in NON_AUTHORITATIVE_AUTHORITIES or not bool(analysis.get("authoritative_negative"))
    return detection.status == "POSSIBLE_STATEMENT" and non_authoritative

def process_one(raw, key="", force=False, progress=None, email=""):
    doi = normalize_doi(raw)
    if not doi:return Result("", processing_status="INVALID_DOI")
    cached = load_result(doi)
    if cached and not force and cached.get("processing_status") == "COMPLETE":
        return Result(**{k:v for k,v in cached.items() if k in Result.__dataclass_fields__})
    result=Result(doi)
    try:work=get_work(doi,key)
    except Exception as exc:
        result.processing_status="OPENALEX_ERROR";result.notes=str(exc);return result
    result.title=work.get("title") or "";result.publication_year=work.get("publication_year");result.openalex_url=work.get("id") or "";result.openalex_id=result.openalex_url.rsplit("/",1)[-1]
    usable=[];logs=[];notes=[];supplement_links=[];supplement_labels=[]
    for candidate in all_candidates(doi,work,email):
        if progress:progress(f"{doi}: {candidate['source']}")
        analysis=retrieve_source(candidate,key)
        # Preserve supplement evidence even if this representation is later rejected as metadata-only.
        if analysis.get('supplementary_material_available'):
            for u in analysis.get('supplementary_material_links') or []:
                if u not in supplement_links:supplement_links.append(u)
            for label in analysis.get('supplementary_material_labels') or []:
                if label not in supplement_labels:supplement_labels.append(label)
        log={"source":candidate["source"],"format":candidate["format"],"url":candidate["url"],"http_status":analysis.get("http_status"),"failure_class":analysis.get("failure_class"),"cache_hit":analysis.get("cache_hit"),"continued_discovery":False,"continuation_reason":None}
        logs.append(log)
        if not analysis["document"]:
            notes.append(f"{candidate['source']}: FAILED {analysis['failure_class']}");continue
        document=analysis["document"];preview="\n".join(block.text for block in document.blocks)
        if is_metadata_only_html(preview,analysis.get("url") or candidate.get("url"),analysis.get("format") or candidate.get("format")):
            log["continued_discovery"]=True;log["continuation_reason"]="metadata_only";notes.append(f"{candidate['source']}: METADATA_ONLY; continuing discovery");continue
        detection=detect(document);analysis["authoritative_negative"]=authoritative_negative(candidate,analysis);usable.append((candidate["priority"],analysis,detection,candidate));notes.append(f"{candidate['source']}: {detection.status}; cache={analysis['cache_hit']}")
        if should_continue_discovery(candidate,analysis,detection):
            log["continued_discovery"]=True;log["continuation_reason"]="non_authoritative_possible";notes.append(f"{candidate['source']}: POSSIBLE from non-authoritative source retained; continuing discovery");continue
        if detection.status=="FULL_STATEMENT_FOUND":break
    result.retrieval_attempt_count=len(logs);result.retrieval_attempts_json=json.dumps(logs,ensure_ascii=False);result.notes=" | ".join(notes)
    result.supplementary_material_available=bool(supplement_links or supplement_labels)
    result.supplementary_material_links=json.dumps(supplement_links,ensure_ascii=False) if supplement_links else ""
    result.supplementary_material_labels=json.dumps(supplement_labels,ensure_ascii=False) if supplement_labels else ""
    if not usable:
        result.processing_status="FULL_TEXT_UNAVAILABLE";result.statement_status="NOT_ASSESSED_RETRIEVAL_FAILED";result.retrieval_failure_class=next((x.get("failure_class") for x in reversed(logs) if x.get("failure_class")),"");save_result(doi,result.row());return result
    rank={"FULL_STATEMENT_FOUND":3,"POSSIBLE_STATEMENT":2,"NO_STATEMENT_FOUND":1}
    _,analysis,detection,candidate=max(usable,key=lambda item:(rank[item[2].status],bool(item[2].heading),bool(item[1].get("authoritative_negative")),-item[0]))
    document=analysis["document"];result.fulltext_available=True;result.fulltext_source=analysis["source"];result.fulltext_format=analysis["format"];result.retrieval_url=analysis["url"];result.text_characters=document.raw_characters
    result.extracted_text_preview="\n\n".join(("# " if block.kind=="heading" else "")+block.text for block in document.blocks)[:12000]
    mapping={"statement_status":"status","statement_found":"found","statement_heading":"heading","statement_text":"text","detection_method":"method","candidate_count":"candidate_count","heading_candidates":"heading_candidates","fallback_candidates":"fallback_candidates","rejected_candidates":"rejected_candidates","rejection_reason":"rejection_reason","contains_data_availability_phrase":"contains_data_availability_phrase"}
    for rk,dk in mapping.items():setattr(result,rk,getattr(detection,dk))
    if detection.status=="NO_STATEMENT_FOUND" and not analysis.get("authoritative_negative"):
        result.statement_status="VOR_NOT_VERIFIED";result.rejection_reason="No DAS detected in a non-authoritative or incomplete representation; version of record not verified"
    if detection.found:
        for k,v in classify(detection.text).items():setattr(result,k,v)
    result.processing_status="COMPLETE";save_result(doi,result.row());return result
