from dataclasses import dataclass, asdict
from typing import Any

@dataclass
class CorpusRecord:
    openalex_id: str
    doi: str | None
    title: str
    publication_year: int | None
    publication_date: str | None
    work_type: str | None
    source_title: str | None
    publisher: str | None
    issn_l: str | None
    authors: list[str]
    authorships: list[dict[str, Any]]
    institution_ids: list[str]
    raw_affiliation_strings: list[str]
    is_oa: bool | None
    oa_status: str | None
    landing_page_url: str | None
    pdf_url: str | None
    openalex_url: str

    def to_dict(self):
        return asdict(self)
