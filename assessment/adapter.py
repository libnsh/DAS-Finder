"""Adapter between the existing DAS Finder engine and the v5 assessment queue."""
from __future__ import annotations

from dataset_links import compare_dataset_links, extract_das_links, normalize_dataset_identifier
from preregistration import detect_protocol_registration
from datetime import datetime, timezone
from typing import Callable, Optional
from assessment.models import AssessmentQueueRecord
from assessment.status import ASSESSED, ASSESSMENT_FAILED, IN_PROGRESS, RETRIEVED, RETRIEVAL_FAILED, NO_RETRIEVABLE_SOURCE, FULL_STATEMENT_FOUND, POSSIBLE_STATEMENT, NO_STATEMENT_FOUND, DAS_UNDETERMINED

ADAPTER_VERSION = "5.0-alpha"

def _now(): return datetime.now(timezone.utc).isoformat()
def _clean(v):
    if v is None:return None
    v=str(v).strip();return v if v else None
def _append_note(old,new):
    new=_clean(new);old=_clean(old)
    if not new:return old
    return new if not old else f"{old} | {new}"

def reset_result_fields(r):
    for name in ('retrieval_source','retrieval_url','das_heading','das_text','undetermined_reason','openly_available','available_on_request','not_publicly_available','contained_in_article_or_supplement','contained_in_supplement','code_available','other_access','supplementary_material_available','supplementary_material_links','supplementary_material_labels','das_extracted_links','das_dataset_dois','dataset_link_match','preregistration_detected','preregistration_text','preregistration_links','preregistration_platform','preregistration_method','registration_status','registration_found','registration_type','registration_timing','preregistration_explicit','registration_registry','registration_identifier','registration_url','protocol_found','protocol_status','protocol_doi','protocol_url','registration_heading','registration_evidence','registration_reason_code','registration_detection_method','last_error','assessed_at','detector_version','pre_llm_das_status','pre_llm_das_text','llm_model','llm_reason','llm_recommended_status','llm_evidence','llm_confidence','llm_error'):
        setattr(r,name,None)
    r.llm_used=False
    r.final_decision_method="deterministic"
    return r

def map_retrieval_status(x):
    p=_clean(getattr(x,'processing_status',None)) or ''
    if bool(getattr(x,'fulltext_available',False)):return RETRIEVED
    if p=='FULL_TEXT_UNAVAILABLE':return NO_RETRIEVABLE_SOURCE
    return RETRIEVAL_FAILED

def map_das_status(x):
    s=_clean(getattr(x,'statement_status',None)) or ''
    p=_clean(getattr(x,'processing_status',None)) or ''
    if s==FULL_STATEMENT_FOUND:return FULL_STATEMENT_FOUND
    if s==POSSIBLE_STATEMENT:return POSSIBLE_STATEMENT
    if s==NO_STATEMENT_FOUND:return NO_STATEMENT_FOUND
    if s in {'VOR_NOT_VERIFIED','NOT_ASSESSED_RETRIEVAL_FAILED'}:return DAS_UNDETERMINED
    if p!='COMPLETE':return DAS_UNDETERMINED
    return DAS_UNDETERMINED

MIN_CLASSIFICATION_PREVIEW_CHARS = 150
MIN_GENERIC_PREVIEW_CHARS = 500
EVIDENCE_TIER_PRIORITY = {"A":60,"B":50,"C":40,"D":30,"E":20,"F":10}

def _text_length(value): return len(_clean(value) or "")

def _applicability_source(x):
    source=(_clean(getattr(x,'fulltext_source',None)) or '').lower();fmt=(_clean(getattr(x,'fulltext_format',None)) or '').lower();url=(_clean(getattr(x,'retrieval_url',None)) or '').lower()
    repo=any(m in source or m in url for m in ('repository','whiterose','eprints','institutional'))
    if fmt in {'jats_xml','tei_xml'}: return 'JATS'
    if fmt=='elsevier_xml' or 'article_api' in source: return 'PUBLISHER_API'
    if fmt=='xml': return 'REPOSITORY_HTML' if repo else 'PUBLISHER_XML'
    if fmt=='html': return 'REPOSITORY_HTML' if repo else 'PUBLISHER_HTML'
    if fmt=='pdf': return 'REPOSITORY_PDF' if repo else 'PDF'
    return 'METADATA'

def _select_applicability_evidence(r,x):
    cp=_clean(getattr(x,'classification_text_preview',None));gp=_clean(getattr(x,'extracted_text_preview',None));pt=_clean(getattr(x,'publisher_type_normalised',None)) or _clean(getattr(r,'publisher_type_normalised',None));src=_applicability_source(x)
    if _text_length(cp)>=MIN_CLASSIFICATION_PREVIEW_CHARS and pt:return cp,src,'A'
    if _text_length(cp)>=MIN_CLASSIFICATION_PREVIEW_CHARS:return cp,src,'B'
    if _text_length(gp)>=MIN_GENERIC_PREVIEW_CHARS:return gp,src,'C'
    if pt:return None,'METADATA','D'
    if _clean(getattr(r,'title',None)) or _clean(getattr(r,'work_type',None)):return None,'METADATA','E'
    return None,None,'F'

def _should_replace_applicability_evidence(r,new_tier):
    old=_clean(getattr(r,'applicability_evidence_tier',None))
    return old is None or EVIDENCE_TIER_PRIORITY.get(new_tier,0)>EVIDENCE_TIER_PRIORITY.get(old,0)

def apply_pass1_applicability_evidence(r,x):
    text,source,tier=_select_applicability_evidence(r,x)
    if not _should_replace_applicability_evidence(r,tier):return r
    r.applicability_text=text;r.applicability_evidence_source=source;r.applicability_evidence_tier=tier;return r

def apply_engine_result(r,x,detector_version):
    r.pre_llm_das_status=None
    r.pre_llm_das_text=None
    r.llm_used=False
    r.llm_model=None
    r.llm_reason=None
    r.llm_recommended_status=None
    r.llm_evidence=None
    r.llm_confidence=None
    r.llm_error=None
    r.final_decision_method="deterministic"
    engine_source_title=_clean(getattr(x,'source_title',None))
    engine_publisher=_clean(getattr(x,'publisher',None))
    engine_work_type=_clean(getattr(x,'work_type',None))
    if engine_source_title:r.source_title=engine_source_title
    if engine_publisher:r.publisher=engine_publisher
    if engine_work_type:r.work_type=engine_work_type
    r.publisher_type_raw=_clean(getattr(x,'publisher_type_raw',None))
    r.publisher_type_normalised=_clean(getattr(x,'publisher_type_normalised',None))
    r.publisher_type_source=_clean(getattr(x,'publisher_type_source',None))
    r.publisher_type_evidence=_clean(getattr(x,'publisher_type_evidence',None))
    r.publisher_type_confidence=_clean(getattr(x,'publisher_type_confidence',None))
    publisher_type_conflict=getattr(x,'publisher_type_conflict',None)
    r.publisher_type_conflict=bool(publisher_type_conflict) if publisher_type_conflict is not None else None
    apply_pass1_applicability_evidence(r,x)
    engine_is_oa=getattr(x,'is_oa',None)
    if engine_is_oa is not None:r.is_oa=bool(engine_is_oa)
    engine_oa_status=_clean(getattr(x,'oa_status',None))
    engine_oa_url=_clean(getattr(x,'oa_url',None))
    if engine_oa_status:r.oa_status=engine_oa_status
    if engine_oa_url:r.oa_url=engine_oa_url
    engine_preregistration_detected=getattr(x,'preregistration_detected',None)
    if engine_preregistration_detected is not None:
        r.preregistration_detected=bool(engine_preregistration_detected)
    r.preregistration_text=_clean(getattr(x,'preregistration_text',None))
    r.preregistration_links=_clean(getattr(x,'preregistration_links',None))
    r.preregistration_platform=_clean(getattr(x,'preregistration_platform',None))
    r.preregistration_method=_clean(getattr(x,'preregistration_method',None))
    registration = getattr(x, 'protocol_registration', None)
    if registration is not None:
        r.registration_status = getattr(getattr(registration, 'status', None), 'value', getattr(registration, 'status', None))
        r.registration_found = getattr(registration, 'registration_found', None)
        r.registration_type = getattr(getattr(registration, 'registration_type', None), 'value', getattr(registration, 'registration_type', None))
        r.registration_timing = getattr(getattr(registration, 'registration_timing', None), 'value', getattr(registration, 'registration_timing', None))
        r.preregistration_explicit = getattr(registration, 'preregistration_explicit', None)
        r.registration_registry = _clean(getattr(registration, 'registry', None))
        r.registration_identifier = _clean(getattr(registration, 'registration_identifier', None))
        r.registration_url = _clean(getattr(registration, 'registration_url', None))
        r.protocol_found = getattr(registration, 'protocol_found', None)
        r.protocol_status = getattr(getattr(registration, 'protocol_status', None), 'value', getattr(registration, 'protocol_status', None))
        r.protocol_doi = _clean(getattr(registration, 'protocol_doi', None))
        r.protocol_url = _clean(getattr(registration, 'protocol_url', None))
        r.registration_heading = _clean(getattr(registration, 'heading', None))
        r.registration_evidence = _clean(getattr(registration, 'evidence_text', None))
        r.registration_reason_code = getattr(getattr(registration, 'reason_code', None), 'value', getattr(registration, 'reason_code', None))
        r.registration_detection_method = getattr(getattr(registration, 'detection_method', None), 'value', getattr(registration, 'detection_method', None))
    r.retrieval_status=map_retrieval_status(x)
    r.retrieval_source=_clean(getattr(x,'fulltext_source',None))
    r.retrieval_url=_clean(getattr(x,'retrieval_url',None))
    r.das_status=map_das_status(x)
    statement_status=_clean(getattr(x,'statement_status',None)) or ''
    processing_status=_clean(getattr(x,'processing_status',None)) or ''
    if r.das_status == DAS_UNDETERMINED:
        if statement_status == 'VOR_NOT_VERIFIED':r.undetermined_reason='VOR_NOT_VERIFIED'
        elif r.retrieval_status == RETRIEVAL_FAILED:r.undetermined_reason='RETRIEVAL_FAILED'
        elif r.retrieval_status == NO_RETRIEVABLE_SOURCE:r.undetermined_reason='NO_RETRIEVABLE_SOURCE'
        elif processing_status != 'COMPLETE':r.undetermined_reason='OTHER_INCOMPLETE_PROCESSING'
        else:r.undetermined_reason='OTHER_INSUFFICIENT_EVIDENCE'
    else:r.undetermined_reason=None
    r.das_heading=_clean(getattr(x,'statement_heading',None))
    r.das_text=_clean(getattr(x,'statement_text',None))
    r.supplementary_material_available=bool(getattr(x,'supplementary_material_available',False))
    r.supplementary_material_links=_clean(getattr(x,'supplementary_material_links',None))
    r.supplementary_material_labels=_clean(getattr(x,'supplementary_material_labels',None))
    found=bool(getattr(x,'statement_found',False))
    if found:
        r.openly_available=bool(getattr(x,'openly_available',False));r.available_on_request=bool(getattr(x,'available_on_request',False));r.not_publicly_available=bool(getattr(x,'not_publicly_available',False))
        a=bool(getattr(x,'contained_in_article',False));s=bool(getattr(x,'contained_in_supplement',False));r.contained_in_supplement=s;r.contained_in_article_or_supplement=a or s
        r.code_available=bool(getattr(x,'code_available',False));r.other_access=bool(getattr(x,'other_access',False))
    else:
        r.openly_available=r.available_on_request=r.not_publicly_available=None
        r.contained_in_article_or_supplement=r.contained_in_supplement=None
        r.code_available=r.other_access=None

    # Derived link evidence is calculated only from a validated full statement.
    extracted_links = extract_das_links(r.das_text or "") if r.das_status == FULL_STATEMENT_FOUND else []
    r.das_extracted_links = " | ".join(extracted_links) or None
    dataset_dois=[]
    for value in extracted_links:
        normalized=normalize_dataset_identifier(value)
        if normalized.startswith("10.") and normalized not in dataset_dois:
            dataset_dois.append(normalized)
    r.das_dataset_dois = " | ".join(dataset_dois) or None
    r.dataset_link_match = compare_dataset_links(r.symplectic_associated_dataset_link or "", extracted_links)


    r.assessment_status=ASSESSED;r.assessed_at=_now();r.detector_version=detector_version;r.notes=_append_note(r.notes,getattr(x,'notes',None));return r

def apply_exception(r,exc,detector_version):
    r.assessment_status=ASSESSMENT_FAILED;r.retrieval_status=RETRIEVAL_FAILED;r.das_status=DAS_UNDETERMINED;r.undetermined_reason='RETRIEVAL_FAILED';r.last_error=f"{type(exc).__name__}: {exc}";r.assessed_at=_now();r.detector_version=detector_version;return r

def assess_record(r,process_one,*,key='',email='',force=False,progress=None,detector_version='v4-engine'):
    r.assessment_attempts+=1;r.assessment_status=IN_PROGRESS;r.last_error=None
    if force:reset_result_fields(r);r.assessment_status=IN_PROGRESS
    if not r.doi:
        r.assessment_status=ASSESSED;r.retrieval_status=NO_RETRIEVABLE_SOURCE;r.das_status=DAS_UNDETERMINED;r.undetermined_reason='NO_RETRIEVABLE_SOURCE';r.notes=_append_note(r.notes,'No DOI is present in the frozen OpenAlex corpus; the DOI-based DAS engine was not invoked.');r.assessed_at=_now();r.detector_version=detector_version;return r
    try:return apply_engine_result(r,process_one(r.doi,key=key,force=force,progress=progress,email=email),detector_version)
    except Exception as exc:return apply_exception(r,exc,detector_version)
