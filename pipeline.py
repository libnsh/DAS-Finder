import json
from time import monotonic
from cache_store import load_result, save_result
from detection import detect
from fulltext import retrieve_source
from source_operation import retrieve_source_bounded
from metadata_guard import is_metadata_only_html
from models import Result
from openalex_client import get_work, normalize_doi
from retrieval import all_candidates, authoritative_negative
from statement_classifier import classify
from preregistration import detect_preregistration, detect_protocol_registration
from publication_type import PublicationTypeEvidence, choose_publication_type


CLASSIFICATION_SECTION_HEADINGS = (
    "methods", "methods summary", "materials and methods", "methodology",
    "experimental", "experimental section", "study design", "data and methods",
    "data sources", "analysis", "statistical analysis", "analytical methods",
)
CLASSIFICATION_SECONDARY_HEADINGS = (
    "results", "results and discussion", "findings",
)

def _normalise_heading(value):
    return " ".join(str(value or "").strip().lower().rstrip(":").split())

def _heading_matches(value, targets):
    heading = _normalise_heading(value)
    return any(heading == target or heading.startswith(target + " ") for target in targets)

def build_classification_text_preview(document, limit=12000):
    """Prioritise methods-like sections; fall back to results then document start."""
    blocks = [b for b in document.blocks if getattr(b, "text", None)]
    sections = []
    current_heading = None
    current_lines = []
    preamble = []
    for block in blocks:
        text = str(block.text).strip()
        if not text:
            continue
        if getattr(block, "kind", None) == "heading":
            if current_heading is not None:
                sections.append((current_heading, current_lines))
            current_heading = text
            current_lines = []
        elif current_heading is None:
            preamble.append(text)
        else:
            current_lines.append(text)
    if current_heading is not None:
        sections.append((current_heading, current_lines))

    def render(selected):
        return "\n\n".join(
            "# " + heading + ("\n" + "\n".join(lines) if lines else "")
            for heading, lines in selected
        )

    primary = [section for section in sections if _heading_matches(section[0], CLASSIFICATION_SECTION_HEADINGS)]
    secondary = [section for section in sections if _heading_matches(section[0], CLASSIFICATION_SECONDARY_HEADINGS)]
    chosen = render(primary)
    if not chosen:
        chosen = render(secondary)
    if not chosen:
        chosen = "\n\n".join(("# " if getattr(b, "kind", None) == "heading" else "") + str(b.text) for b in blocks)
    return chosen[:limit]

NON_AUTHORITATIVE_AUTHORITIES = {
    "discovery", "repository_copy", "trusted_archive",
    "accepted_manuscript", "submitted_manuscript",
}

def should_continue_discovery(candidate, analysis, detection):
    authority = str(candidate.get("authority") or "discovery")
    non_authoritative = bool(candidate.get("repository")) or authority in NON_AUTHORITATIVE_AUTHORITIES or not bool(analysis.get("authoritative_negative"))
    return detection.status == "POSSIBLE_STATEMENT" and non_authoritative


ARTICLE_RETRIEVAL_BUDGET_SECONDS = 240
SOURCE_ATTEMPT_LIMITS = {
    "openalex_oa": 3,
    "openalex_repository": 3,
    "openalex_content": 2,
}

def _normalized_candidate_url(candidate):
    return str(candidate.get("url") or "").strip().lower().rstrip("/")

def _prepare_candidates(candidates):
    """Deduplicate by target URL and cap high-volume source families.

    The first occurrence keeps the existing retrieval priority/order. The same
    URL is never retried under a different label or format.
    """
    seen_urls = set()
    source_counts = {}
    prepared = []
    for candidate in candidates:
        url = _normalized_candidate_url(candidate)
        if not url or url in seen_urls:
            continue
        source = str(candidate.get("source") or "").strip().lower()
        limit = SOURCE_ATTEMPT_LIMITS.get(source)
        count = source_counts.get(source, 0)
        if limit is not None and count >= limit:
            continue
        seen_urls.add(url)
        source_counts[source] = count + 1
        prepared.append(candidate)
    return prepared

# Kept as a compatibility alias for the existing focused tests.
def _dedupe_candidates(candidates):
    return _prepare_candidates(candidates)

def apply_preregistration_detection(result, document):
    """Populate preregistration evidence independently of DAS classification."""
    if document is None:
        return result
    article_text="\n".join(block.text for block in document.blocks if getattr(block,"text",None))
    evidence=detect_preregistration(article_text)
    result.preregistration_detected=bool(evidence.detected)
    result.preregistration_text=evidence.text or ""
    result.preregistration_links=" | ".join(evidence.links) if evidence.links else ""
    result.preregistration_platform=evidence.platform or ""
    result.preregistration_method=evidence.method or ""
    registration=detect_protocol_registration(article_text)
    result.protocol_registration=registration
    result.registration_status=registration.status.value
    result.registration_found=registration.registration_found
    result.registration_type=registration.registration_type.value if registration.registration_type else ""
    result.registration_timing=registration.registration_timing.value if registration.registration_timing else ""
    result.preregistration_explicit=registration.preregistration_explicit
    result.registration_registry=registration.registry or ""
    result.registration_identifier=registration.registration_identifier or ""
    result.registration_url=registration.registration_url or ""
    result.protocol_found=registration.protocol_found
    result.protocol_status=registration.protocol_status.value if registration.protocol_status else ""
    result.protocol_doi=registration.protocol_doi or ""
    result.protocol_url=registration.protocol_url or ""
    result.registration_heading=registration.heading or ""
    result.registration_evidence=registration.evidence_text or ""
    result.registration_reason_code=registration.reason_code.value if registration.reason_code else ""
    result.registration_detection_method=registration.detection_method.value
    return result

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
    result.title=work.get("title") or "";result.publication_year=work.get("publication_year");result.work_type=work.get("type") or "";result.openalex_url=work.get("id") or "";result.openalex_id=result.openalex_url.rsplit("/",1)[-1]
    primary_location=work.get("primary_location") or {}
    primary_source=primary_location.get("source") or {}
    result.source_title=primary_source.get("display_name") or ""
    result.publisher=(primary_source.get("host_organization_name") or primary_source.get("host_organization") or "")
    open_access=work.get("open_access") or {}
    result.is_oa=open_access.get("is_oa")
    result.oa_status=open_access.get("oa_status") or ""
    result.oa_url=open_access.get("oa_url") or ""
    usable=[];logs=[];notes=[];supplement_links=[];supplement_labels=[];publisher_type_candidates=[]
    candidates=_prepare_candidates(list(all_candidates(doi,work,email)))
    article_retrieval_started=monotonic()
    for candidate in candidates:
        remaining_budget=ARTICLE_RETRIEVAL_BUDGET_SECONDS-(monotonic()-article_retrieval_started)
        if remaining_budget <= 0:
            notes.append("ARTICLE_RETRIEVAL_BUDGET_EXHAUSTED")
            if progress:progress(f"{doi}: ARTICLE_RETRIEVAL_BUDGET_EXHAUSTED")
            break
        if progress:progress(f"{doi}: {candidate['source']}")
        source_timeout=max(1,min(120,int(remaining_budget)))
        analysis=retrieve_source_bounded(candidate,key,timeout=source_timeout)
        if analysis.get("publisher_type_raw") and analysis.get("publisher_type_normalised"):
            publisher_type_candidates.append(PublicationTypeEvidence(
                raw_type=analysis["publisher_type_raw"],
                normalised_type=analysis["publisher_type_normalised"],
                source=analysis.get("publisher_type_source") or "PUBLISHER_HTML",
                evidence=analysis.get("publisher_type_evidence") or analysis["publisher_type_raw"],
                confidence=analysis.get("publisher_type_confidence") or "MEDIUM",
            ))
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
    best_publisher_type=choose_publication_type(publisher_type_candidates)
    result.publisher_type_raw=best_publisher_type.raw_type or ""
    result.publisher_type_normalised=best_publisher_type.normalised_type or ""
    result.publisher_type_source=best_publisher_type.source or ""
    result.publisher_type_evidence=best_publisher_type.evidence or ""
    result.publisher_type_confidence=best_publisher_type.confidence or ""
    result.publisher_type_conflict=bool(best_publisher_type.conflict)
    if not usable:
        result.processing_status="FULL_TEXT_UNAVAILABLE";result.statement_status="NOT_ASSESSED_RETRIEVAL_FAILED";result.retrieval_failure_class=next((x.get("failure_class") for x in reversed(logs) if x.get("failure_class")),"");save_result(doi,result.row());return result
    rank={"FULL_STATEMENT_FOUND":3,"POSSIBLE_STATEMENT":2,"NO_STATEMENT_FOUND":1}
    _,analysis,detection,candidate=max(usable,key=lambda item:(rank[item[2].status],bool(item[2].heading),bool(item[1].get("authoritative_negative")),-item[0]))
    document=analysis["document"];result.fulltext_available=True;result.fulltext_source=analysis["source"];result.fulltext_format=analysis["format"];result.retrieval_url=analysis["url"];result.text_characters=document.raw_characters
    apply_preregistration_detection(result,document)
    result.extracted_text_preview="\n\n".join(("# " if block.kind=="heading" else "")+block.text for block in document.blocks)[:12000]
    result.classification_text_preview=build_classification_text_preview(document)
    mapping={"statement_status":"status","statement_found":"found","statement_heading":"heading","statement_text":"text","detection_method":"method","candidate_count":"candidate_count","heading_candidates":"heading_candidates","fallback_candidates":"fallback_candidates","rejected_candidates":"rejected_candidates","rejection_reason":"rejection_reason","contains_data_availability_phrase":"contains_data_availability_phrase"}
    for rk,dk in mapping.items():setattr(result,rk,getattr(detection,dk))
    if detection.status=="NO_STATEMENT_FOUND" and not analysis.get("authoritative_negative"):
        result.statement_status="VOR_NOT_VERIFIED";result.rejection_reason="No DAS detected in a non-authoritative or incomplete representation; version of record not verified"
    if detection.found:
        for k,v in classify(detection.text).items():setattr(result,k,v)
    result.processing_status="COMPLETE";save_result(doi,result.row());return result
