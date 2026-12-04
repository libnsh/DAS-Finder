"""Data model for the DAS Finder v5 assessment queue."""
from dataclasses import asdict, dataclass
from typing import Optional

from assessment.status import NOT_ASSESSED, NOT_ATTEMPTED, DAS_NOT_ASSESSED

APPLICABILITY_NOT_ASSESSED = "NOT_ASSESSED"
APPLICABILITY_EVIDENCE_INSUFFICIENT = "EVIDENCE_INSUFFICIENT"
APPLICABILITY_ASSESSED = "ASSESSED"
APPLICABILITY_REVIEW_REQUIRED = "REVIEW_REQUIRED"
APPLICABILITY_FINAL = "FINAL"
APPLICABILITY_STATUSES = {APPLICABILITY_NOT_ASSESSED, APPLICABILITY_EVIDENCE_INSUFFICIENT, APPLICABILITY_ASSESSED, APPLICABILITY_REVIEW_REQUIRED, APPLICABILITY_FINAL}
APPLICABILITY_EVIDENCE_TIERS = {"A", "B", "C", "D", "E", "F"}
APPLICABILITY_EVIDENCE_SOURCES = {"JATS", "PUBLISHER_HTML", "PUBLISHER_XML", "PUBLISHER_API", "REPOSITORY_HTML", "REPOSITORY_PDF", "PDF", "ABSTRACT", "METADATA"}
APPLICABILITY_SCHEMA_VERSION = "1"
APPLICABILITY_CLASSIFIER_VERSION = "1.0"
APPLICABILITY_REVIEW_METHODS = {"MANUAL", "LLM_REVIEW"}

@dataclass
class AssessmentQueueRecord:
    corpus_id: str
    openalex_id: str
    source_population: Optional[str] = None
    input_group: Optional[str] = None
    input_row_number: Optional[int] = None
    symplectic_associated_dataset_link: Optional[str] = None
    das_extracted_links: Optional[str] = None
    das_dataset_dois: Optional[str] = None
    dataset_link_match: Optional[str] = None
    preregistration_detected: Optional[bool] = None
    preregistration_text: Optional[str] = None
    preregistration_links: Optional[str] = None
    preregistration_platform: Optional[str] = None
    preregistration_method: Optional[str] = None

    # Broader protocol / registration evidence.
    registration_status: Optional[str] = None
    registration_found: Optional[bool] = None
    registration_type: Optional[str] = None
    registration_timing: Optional[str] = None
    preregistration_explicit: Optional[bool] = None
    registration_registry: Optional[str] = None
    registration_identifier: Optional[str] = None
    registration_url: Optional[str] = None
    protocol_found: Optional[bool] = None
    protocol_status: Optional[str] = None
    protocol_doi: Optional[str] = None
    protocol_url: Optional[str] = None
    registration_heading: Optional[str] = None
    registration_evidence: Optional[str] = None
    registration_reason_code: Optional[str] = None
    registration_detection_method: Optional[str] = None
    doi: Optional[str] = None
    title: Optional[str] = None
    publication_year: Optional[int] = None
    publication_date: Optional[str] = None
    source_title: Optional[str] = None
    publisher: Optional[str] = None

    # Frozen v1 DAS applicability classification.
    # These fields are independent of the DAS detection result.
    work_type: Optional[str] = None
    publisher_type_raw: Optional[str] = None
    publisher_type_normalised: Optional[str] = None
    publisher_type_source: Optional[str] = None
    publisher_type_evidence: Optional[str] = None
    publisher_type_confidence: Optional[str] = None
    publisher_type_conflict: Optional[bool] = None
    publication_type_raw: Optional[str] = None
    publication_type_normalised: Optional[str] = None
    research_subtype: Optional[str] = None
    das_applicability: Optional[str] = None
    applicability_reason: Optional[str] = None
    applicability_evidence: Optional[str] = None
    applicability_method: Optional[str] = None
    applicability_confidence: Optional[str] = None
    classification_review_required: Optional[bool] = None
    applicability_text: Optional[str] = None
    applicability_evidence_source: Optional[str] = None
    applicability_evidence_tier: Optional[str] = None
    applicability_status: str = APPLICABILITY_NOT_ASSESSED
    applicability_schema_version: Optional[str] = None
    applicability_classifier_version: Optional[str] = None
    applicability_assessed_at: Optional[str] = None
    # Pass 3: write-once snapshot of the automated Pass 2 decision.
    pre_review_research_subtype: Optional[str] = None
    pre_review_das_applicability: Optional[str] = None
    pre_review_applicability_reason: Optional[str] = None
    pre_review_applicability_evidence: Optional[str] = None
    pre_review_applicability_method: Optional[str] = None
    pre_review_applicability_confidence: Optional[str] = None
    # Pass 3 review audit.
    applicability_review_method: Optional[str] = None
    applicability_review_reason: Optional[str] = None
    applicability_reviewed_at: Optional[str] = None
    is_oa: Optional[bool] = None
    oa_status: Optional[str] = None
    oa_url: Optional[str] = None
    landing_page_url: Optional[str] = None
    pdf_url: Optional[str] = None

    assessment_status: str = NOT_ASSESSED
    retrieval_status: str = NOT_ATTEMPTED
    retrieval_source: Optional[str] = None
    retrieval_url: Optional[str] = None

    das_status: str = DAS_NOT_ASSESSED
    undetermined_reason: Optional[str] = None
    das_heading: Optional[str] = None
    das_text: Optional[str] = None

    openly_available: Optional[bool] = None
    available_on_request: Optional[bool] = None
    not_publicly_available: Optional[bool] = None
    contained_in_article_or_supplement: Optional[bool] = None
    contained_in_supplement: Optional[bool] = None
    code_available: Optional[bool] = None
    other_access: Optional[bool] = None

    supplementary_material_available: Optional[bool] = None
    supplementary_material_links: Optional[str] = None
    supplementary_material_labels: Optional[str] = None

    # Immutable snapshot of the deterministic result before any LLM review.
    pre_llm_das_status: Optional[str] = None
    pre_llm_das_text: Optional[str] = None

    # Advisory local-LLM audit trail. These fields do not themselves change
    # the authoritative DAS result.
    llm_used: bool = False
    llm_model: Optional[str] = None
    llm_reason: Optional[str] = None
    llm_recommended_status: Optional[str] = None
    llm_evidence: Optional[str] = None
    llm_confidence: Optional[str] = None
    llm_error: Optional[str] = None

    # Initially "deterministic". A later reconciliation layer may set a more
    # specific controlled value such as "deterministic_plus_llm_review".
    final_decision_method: str = "deterministic"

    assessment_attempts: int = 0
    last_error: Optional[str] = None
    assessed_at: Optional[str] = None
    detector_version: Optional[str] = None
    notes: Optional[str] = None

    def to_dict(self) -> dict:
        return asdict(self)
