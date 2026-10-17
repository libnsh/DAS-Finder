"""Data model for the DAS Finder v5 assessment queue."""
from dataclasses import asdict, dataclass
from typing import Optional
from assessment.status import NOT_ASSESSED, NOT_ATTEMPTED, DAS_NOT_ASSESSED

@dataclass
class AssessmentQueueRecord:
    corpus_id: str
    openalex_id: str
    doi: Optional[str] = None
    title: Optional[str] = None
    publication_year: Optional[int] = None
    publication_date: Optional[str] = None
    source_title: Optional[str] = None
    publisher: Optional[str] = None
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
    assessment_attempts: int = 0
    last_error: Optional[str] = None
    assessed_at: Optional[str] = None
    detector_version: Optional[str] = None
    notes: Optional[str] = None

    def to_dict(self) -> dict:
        return asdict(self)
