from dataclasses import dataclass, asdict


@dataclass
class Block:
    kind: str
    text: str


@dataclass
class Document:
    blocks: list
    format: str
    raw_characters: int


@dataclass
class Detection:
    status: str = "NO_STATEMENT_FOUND"
    found: bool = False
    heading: str = ""
    text: str = ""
    method: str = "none"
    candidate_count: int = 0
    heading_candidates: str = ""
    fallback_candidates: str = ""
    rejected_candidates: str = ""
    rejection_reason: str = ""
    contains_data_availability_phrase: bool = False


@dataclass
class Result:
    doi: str
    title: str = ""
    publication_year: object = None
    work_type: str = ""
    publisher_type_raw: str = ""
    publisher_type_normalised: str = ""
    publisher_type_source: str = ""
    publisher_type_evidence: str = ""
    publisher_type_confidence: str = ""
    publisher_type_conflict: bool = False
    source_title: str = ""
    publisher: str = ""
    is_oa: object = None
    oa_status: str = ""
    oa_url: str = ""

    # Legacy preregistration fields retained for backwards compatibility.
    preregistration_detected: object = None
    preregistration_text: str = ""
    preregistration_links: str = ""
    preregistration_platform: str = ""
    preregistration_method: str = ""

    # Broader protocol / registration evidence. These are deliberately flat so
    # Result.row() can persist them through the existing cache mechanism.
    registration_status: str = ""
    registration_found: object = None
    registration_type: str = ""
    registration_timing: str = ""
    preregistration_explicit: object = None
    registration_registry: str = ""
    registration_identifier: str = ""
    registration_url: str = ""
    protocol_found: object = None
    protocol_status: str = ""
    protocol_doi: str = ""
    protocol_url: str = ""
    registration_heading: str = ""
    registration_evidence: str = ""
    registration_reason_code: str = ""
    registration_detection_method: str = ""

    openalex_id: str = ""
    openalex_url: str = ""
    processing_status: str = "NOT_STARTED"
    fulltext_available: bool = False
    fulltext_source: str = ""
    fulltext_format: str = ""
    retrieval_url: str = ""
    text_characters: int = 0
    retrieval_failure_class: str = ""
    retrieval_attempt_count: int = 0
    retrieval_attempts_json: str = ""
    statement_status: str = "NOT_ASSESSED"
    statement_found: bool = False
    statement_heading: str = ""
    statement_text: str = ""
    detection_method: str = ""
    candidate_count: int = 0
    heading_candidates: str = ""
    fallback_candidates: str = ""
    rejected_candidates: str = ""
    rejection_reason: str = ""
    contains_data_availability_phrase: bool = False
    openly_available: bool = False
    code_available: bool = False
    controlled_access: bool = False
    available_on_request: bool = False
    contained_in_article: bool = False
    contained_in_supplement: bool = False
    no_new_data: bool = False
    not_publicly_available: bool = False
    other_access: bool = False
    classification_evidence: str = ""
    supplementary_material_available: bool = False
    supplementary_material_links: str = ""
    supplementary_material_labels: str = ""
    extracted_text_preview: str = ""
    classification_text_preview: str = ""
    notes: str = ""

    def row(self):
        return asdict(self)
