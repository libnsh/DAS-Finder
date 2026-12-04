"""Assessment queue builder and persistence for DAS Finder v5."""
from __future__ import annotations

import csv
import sys
from dataclasses import fields
from pathlib import Path
from typing import Iterable, Sequence

from assessment.models import (
    APPLICABILITY_ASSESSED, APPLICABILITY_EVIDENCE_SOURCES, APPLICABILITY_EVIDENCE_TIERS,
    APPLICABILITY_NOT_ASSESSED, APPLICABILITY_REVIEW_REQUIRED, APPLICABILITY_STATUSES,
    AssessmentQueueRecord,
)

QUEUE_FIELDNAMES = [field.name for field in fields(AssessmentQueueRecord)]

# OpenAlex records can contain very large serialized authorship and
# affiliation fields. Increase Python's CSV field-size limit safely.
_csv_limit = sys.maxsize

while True:
    try:
        csv.field_size_limit(_csv_limit)
        break
    except OverflowError:
        _csv_limit //= 10


def _clean_optional(value):
    if value is None:
        return None
    value = str(value).strip()
    return value if value else None


def _parse_optional_int(value):
    value = _clean_optional(value)
    return None if value is None else int(value)
def _parse_year(value):
    value = _clean_optional(value)
    return None if value is None else int(value)


def _parse_optional_bool(value):
    value = _clean_optional(value)
    if value is None:
        return None
    lowered = value.lower()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    raise ValueError(f"Invalid boolean value in assessment queue: {value!r}")


def _legacy_applicability_status(row: dict) -> str:
    explicit = _clean_optional(row.get("applicability_status"))
    if explicit is not None:
        return explicit
    applicability = _clean_optional(row.get("das_applicability"))
    review_required = _parse_optional_bool(row.get("classification_review_required"))
    if applicability is None:
        return APPLICABILITY_NOT_ASSESSED
    return APPLICABILITY_REVIEW_REQUIRED if review_required is True else APPLICABILITY_ASSESSED


def _validate_applicability_workflow_fields(record: AssessmentQueueRecord) -> None:
    if record.applicability_status not in APPLICABILITY_STATUSES:
        raise ValueError(f"Invalid applicability_status in assessment queue: {record.applicability_status!r}")
    if record.applicability_evidence_tier is not None and record.applicability_evidence_tier not in APPLICABILITY_EVIDENCE_TIERS:
        raise ValueError(f"Invalid applicability_evidence_tier in assessment queue: {record.applicability_evidence_tier!r}")
    if record.applicability_evidence_source is not None and record.applicability_evidence_source not in APPLICABILITY_EVIDENCE_SOURCES:
        raise ValueError(f"Invalid applicability_evidence_source in assessment queue: {record.applicability_evidence_source!r}")


def _require_openalex_id(row: dict, row_number: int) -> str:
    openalex_id = _clean_optional(row.get("openalex_id"))
    if not openalex_id:
        raise ValueError(f"Corpus row {row_number} has no openalex_id.")
    return openalex_id


def load_corpus_rows(corpus_csv: str | Path) -> list[dict]:
    """Load raw rows from a corpus CSV, preserving quoted embedded newlines."""
    corpus_csv = Path(corpus_csv)
    if not corpus_csv.exists():
        raise FileNotFoundError(f"Corpus file does not exist: {corpus_csv}")

    with corpus_csv.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError(f"Corpus has no CSV header: {corpus_csv}")
        required = {"corpus_id", "openalex_id"}
        missing = required - set(reader.fieldnames)
        if missing:
            raise ValueError("Corpus is missing required fields: " + ", ".join(sorted(missing)))
        return list(reader)


def validate_corpus_identity(rows: Sequence[dict]) -> None:
    if not rows:
        raise ValueError("Cannot build an assessment queue from an empty corpus.")

    seen, duplicates = set(), set()
    for row_number, row in enumerate(rows, start=2):
        openalex_id = _require_openalex_id(row, row_number)
        if openalex_id in seen:
            duplicates.add(openalex_id)
        seen.add(openalex_id)

    if duplicates:
        duplicate_list = ", ".join(sorted(duplicates)[:10])
        extra = f" ... and {len(duplicates) - 10} more" if len(duplicates) > 10 else ""
        raise ValueError(f"Corpus contains duplicate OpenAlex IDs: {duplicate_list}{extra}")


def build_queue(corpus_csv: str | Path) -> list[AssessmentQueueRecord]:
    """Build a new, unassessed queue from a frozen corpus."""
    rows = load_corpus_rows(corpus_csv)
    validate_corpus_identity(rows)
    queue = []

    for row_number, row in enumerate(rows, start=2):
        openalex_id = _require_openalex_id(row, row_number)
        queue.append(AssessmentQueueRecord(
            corpus_id=_clean_optional(row.get("corpus_id")) or "",
            openalex_id=openalex_id,
            doi=_clean_optional(row.get("doi")),
            title=_clean_optional(row.get("title")),
            publication_year=_parse_year(row.get("publication_year")),
            publication_date=_clean_optional(row.get("publication_date")),
            source_title=_clean_optional(row.get("source_title")),
            publisher=_clean_optional(row.get("publisher")),
            work_type=_clean_optional(row.get("work_type")),
            landing_page_url=_clean_optional(row.get("landing_page_url")),
            pdf_url=_clean_optional(row.get("pdf_url")),
        ))

    validate_population(rows, queue)
    return queue


def validate_population(corpus_rows: Sequence[dict], queue: Sequence[AssessmentQueueRecord]) -> None:
    corpus_ids = {_clean_optional(row.get("openalex_id")) for row in corpus_rows}
    queue_ids = {record.openalex_id for record in queue}

    if len(queue) != len(corpus_rows):
        raise ValueError(f"Assessment queue population mismatch: corpus={len(corpus_rows)}, queue={len(queue)}")
    if len(queue_ids) != len(queue):
        raise ValueError("Assessment queue contains duplicate OpenAlex IDs.")

    missing = corpus_ids - queue_ids
    additional = queue_ids - corpus_ids
    if missing or additional:
        parts = ["Assessment queue does not match corpus identity."]
        if missing:
            parts.append(f"Missing from queue: {len(missing)}")
        if additional:
            parts.append(f"Additional queue records: {len(additional)}")
        raise ValueError(" ".join(parts))


def save_queue(queue: Iterable[AssessmentQueueRecord], output_csv: str | Path) -> Path:
    output_csv = Path(output_csv)
    output_csv.parent.mkdir(parents=True, exist_ok=True)
    queue = list(queue)
    if not queue:
        raise ValueError("Refusing to save an empty assessment queue.")

    with output_csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=QUEUE_FIELDNAMES, extrasaction="raise")
        writer.writeheader()
        for record in queue:
            writer.writerow(record.to_dict())
    return output_csv


def load_queue(queue_csv: str | Path) -> list[AssessmentQueueRecord]:
    """Reload a previously saved assessment queue."""
    queue_csv = Path(queue_csv)
    if not queue_csv.exists():
        raise FileNotFoundError(f"Assessment queue does not exist: {queue_csv}")

    records = []
    with queue_csv.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError(f"Assessment queue has no header: {queue_csv}")
        legacy_optional_fields = {'undetermined_reason', 'pre_llm_das_status', 'pre_llm_das_text', 'llm_used', 'llm_model', 'llm_reason', 'llm_recommended_status', 'llm_evidence', 'llm_confidence', 'llm_error', 'final_decision_method', 'source_population', 'input_group', 'input_row_number', 'is_oa', 'oa_status', 'oa_url', 'symplectic_associated_dataset_link', 'das_extracted_links', 'das_dataset_dois', 'dataset_link_match', 'preregistration_detected', 'preregistration_text', 'preregistration_links', 'preregistration_platform', 'preregistration_method'}

        legacy_optional_fields.update({
            "registration_status",
            "registration_found",
            "registration_type",
            "registration_timing",
            "preregistration_explicit",
            "registration_registry",
            "registration_identifier",
            "registration_url",
            "protocol_found",
            "protocol_status",
            "protocol_doi",
            "protocol_url",
            "registration_heading",
            "registration_evidence",
            "registration_reason_code",
            "registration_detection_method",
            "work_type",
            "publication_type_raw",
            "publication_type_normalised",
            "research_subtype",
            "das_applicability",
            "applicability_reason",
            "applicability_evidence",
            "applicability_method",
            "applicability_confidence",
            "classification_review_required",
            "publisher_type_raw",
            "publisher_type_normalised",
            "publisher_type_source",
            "publisher_type_evidence",
            "publisher_type_confidence",
            "publisher_type_conflict",
            "applicability_text",
            "applicability_evidence_source",
            "applicability_evidence_tier",
            "applicability_status",
            "applicability_schema_version",
            "applicability_classifier_version",
            "applicability_assessed_at",
            "pre_review_research_subtype",
            "pre_review_das_applicability",
            "pre_review_applicability_reason",
            "pre_review_applicability_evidence",
            "pre_review_applicability_method",
            "pre_review_applicability_confidence",
            "applicability_review_method",
            "applicability_review_reason",
            "applicability_reviewed_at",
        })
        missing = (set(QUEUE_FIELDNAMES) - legacy_optional_fields) - set(reader.fieldnames)
        if missing:
            raise ValueError("Assessment queue is missing fields: " + ", ".join(sorted(missing)))

        for row in reader:
            record = AssessmentQueueRecord(
                corpus_id=row["corpus_id"],
                openalex_id=row["openalex_id"],
                source_population=_clean_optional(row.get("source_population")),
                input_group=_clean_optional(row.get("input_group")),
                input_row_number=_parse_optional_int(row.get("input_row_number")),
                symplectic_associated_dataset_link=_clean_optional(row.get("symplectic_associated_dataset_link")),
                das_extracted_links=_clean_optional(row.get("das_extracted_links")),
                das_dataset_dois=_clean_optional(row.get("das_dataset_dois")),
                dataset_link_match=_clean_optional(row.get("dataset_link_match")),
                preregistration_detected=_parse_optional_bool(row.get("preregistration_detected")),
                preregistration_text=_clean_optional(row.get("preregistration_text")),
                preregistration_links=_clean_optional(row.get("preregistration_links")),
                preregistration_platform=_clean_optional(row.get("preregistration_platform")),
                preregistration_method=_clean_optional(row.get("preregistration_method")),
                registration_status=_clean_optional(row.get("registration_status")),
                registration_found=_parse_optional_bool(row.get("registration_found")),
                registration_type=_clean_optional(row.get("registration_type")),
                registration_timing=_clean_optional(row.get("registration_timing")),
                preregistration_explicit=_parse_optional_bool(row.get("preregistration_explicit")),
                registration_registry=_clean_optional(row.get("registration_registry")),
                registration_identifier=_clean_optional(row.get("registration_identifier")),
                registration_url=_clean_optional(row.get("registration_url")),
                protocol_found=_parse_optional_bool(row.get("protocol_found")),
                protocol_status=_clean_optional(row.get("protocol_status")),
                protocol_doi=_clean_optional(row.get("protocol_doi")),
                protocol_url=_clean_optional(row.get("protocol_url")),
                registration_heading=_clean_optional(row.get("registration_heading")),
                registration_evidence=_clean_optional(row.get("registration_evidence")),
                registration_reason_code=_clean_optional(row.get("registration_reason_code")),
                registration_detection_method=_clean_optional(row.get("registration_detection_method")),
                doi=_clean_optional(row["doi"]),
                title=_clean_optional(row["title"]),
                publication_year=_parse_year(row["publication_year"]),
                publication_date=_clean_optional(row["publication_date"]),
                source_title=_clean_optional(row["source_title"]),
                publisher=_clean_optional(row["publisher"]),
                work_type=_clean_optional(row.get("work_type")),
                publisher_type_raw=_clean_optional(row.get("publisher_type_raw")),
                publisher_type_normalised=_clean_optional(row.get("publisher_type_normalised")),
                publisher_type_source=_clean_optional(row.get("publisher_type_source")),
                publisher_type_evidence=_clean_optional(row.get("publisher_type_evidence")),
                publisher_type_confidence=_clean_optional(row.get("publisher_type_confidence")),
                publisher_type_conflict=_parse_optional_bool(row.get("publisher_type_conflict")),
                publication_type_raw=_clean_optional(row.get("publication_type_raw")),
                publication_type_normalised=_clean_optional(row.get("publication_type_normalised")),
                research_subtype=_clean_optional(row.get("research_subtype")),
                das_applicability=_clean_optional(row.get("das_applicability")),
                applicability_reason=_clean_optional(row.get("applicability_reason")),
                applicability_evidence=_clean_optional(row.get("applicability_evidence")),
                applicability_method=_clean_optional(row.get("applicability_method")),
                applicability_confidence=_clean_optional(row.get("applicability_confidence")),
                classification_review_required=_parse_optional_bool(row.get("classification_review_required")),
                applicability_text=_clean_optional(row.get("applicability_text")),
                applicability_evidence_source=_clean_optional(row.get("applicability_evidence_source")),
                applicability_evidence_tier=_clean_optional(row.get("applicability_evidence_tier")),
                applicability_status=_legacy_applicability_status(row),
                applicability_schema_version=_clean_optional(row.get("applicability_schema_version")),
                applicability_classifier_version=_clean_optional(row.get("applicability_classifier_version")),
                applicability_assessed_at=_clean_optional(row.get("applicability_assessed_at")),
                pre_review_research_subtype=_clean_optional(row.get("pre_review_research_subtype")),
                pre_review_das_applicability=_clean_optional(row.get("pre_review_das_applicability")),
                pre_review_applicability_reason=_clean_optional(row.get("pre_review_applicability_reason")),
                pre_review_applicability_evidence=_clean_optional(row.get("pre_review_applicability_evidence")),
                pre_review_applicability_method=_clean_optional(row.get("pre_review_applicability_method")),
                pre_review_applicability_confidence=_clean_optional(row.get("pre_review_applicability_confidence")),
                applicability_review_method=_clean_optional(row.get("applicability_review_method")),
                applicability_review_reason=_clean_optional(row.get("applicability_review_reason")),
                applicability_reviewed_at=_clean_optional(row.get("applicability_reviewed_at")),
                is_oa=_parse_optional_bool(row.get("is_oa")),
                oa_status=_clean_optional(row.get("oa_status")),
                oa_url=_clean_optional(row.get("oa_url")),
                landing_page_url=_clean_optional(row["landing_page_url"]),
                pdf_url=_clean_optional(row["pdf_url"]),
                assessment_status=row["assessment_status"],
                retrieval_status=row["retrieval_status"],
                retrieval_source=_clean_optional(row["retrieval_source"]),
                retrieval_url=_clean_optional(row["retrieval_url"]),
                das_status=row["das_status"],
                undetermined_reason=_clean_optional(row.get("undetermined_reason")),
                das_heading=_clean_optional(row["das_heading"]),
                das_text=_clean_optional(row["das_text"]),
                pre_llm_das_status=_clean_optional(row.get("pre_llm_das_status")),
                pre_llm_das_text=_clean_optional(row.get("pre_llm_das_text")),
                llm_used=_parse_optional_bool(row.get("llm_used")) or False,
                llm_model=_clean_optional(row.get("llm_model")),
                llm_reason=_clean_optional(row.get("llm_reason")),
                llm_recommended_status=_clean_optional(row.get("llm_recommended_status")),
                llm_evidence=_clean_optional(row.get("llm_evidence")),
                llm_confidence=_clean_optional(row.get("llm_confidence")),
                llm_error=_clean_optional(row.get("llm_error")),
                final_decision_method=_clean_optional(row.get("final_decision_method")) or "deterministic",
                openly_available=_parse_optional_bool(row["openly_available"]),
                available_on_request=_parse_optional_bool(row["available_on_request"]),
                not_publicly_available=_parse_optional_bool(row["not_publicly_available"]),
                contained_in_article_or_supplement=_parse_optional_bool(row["contained_in_article_or_supplement"]),
                contained_in_supplement=_parse_optional_bool(row["contained_in_supplement"]),
                code_available=_parse_optional_bool(row["code_available"]),
                other_access=_parse_optional_bool(row["other_access"]),
                assessment_attempts=int(row["assessment_attempts"] or 0),
                last_error=_clean_optional(row["last_error"]),
                assessed_at=_clean_optional(row["assessed_at"]),
                detector_version=_clean_optional(row["detector_version"]),
                notes=_clean_optional(row["notes"]),
            )
            _validate_applicability_workflow_fields(record)
            records.append(record)
    return records


def queue_summary(queue: Sequence[AssessmentQueueRecord]) -> dict:
    return {
        "total": len(queue),
        "with_doi": sum(record.doi is not None for record in queue),
        "without_doi": sum(record.doi is None for record in queue),
        "not_assessed": sum(record.assessment_status == "NOT_ASSESSED" for record in queue),
        "in_progress": sum(record.assessment_status == "IN_PROGRESS" for record in queue),
        "assessed": sum(record.assessment_status == "ASSESSED" for record in queue),
        "assessment_failed": sum(record.assessment_status == "ASSESSMENT_FAILED" for record in queue),
    }


# ---------------------------------------------------------------------------
# Bespoke DOI queue support
# ---------------------------------------------------------------------------
import io
import re
from dataclasses import dataclass


@dataclass
class BespokeDOIInput:
    doi: str
    title: str | None = None
    group: str | None = None
    input_row_number: int | None = None
    associated_dataset_link: str | None = None


def normalize_input_doi(value: str) -> str:
    """Normalize DOI input from plain DOIs and DOI URLs.

    URL fragments and query strings are stripped before DOI extraction so
    exported links such as 10.1007/example#abs1 do not become malformed DOIs.
    Internal DOI punctuation is otherwise preserved.
    """
    raw = str(value or "").strip()
    if not raw:
        return ""

    raw = re.sub(
        r"(?i)^(?:doi:\s*|https?://(?:dx\.)?doi\.org/)",
        "",
        raw,
    ).strip()

    # URL decorations are not part of a DOI.
    raw = raw.split("#", 1)[0]
    raw = raw.split("?", 1)[0]

    match = re.search(r"10\.\d{4,9}/\S+", raw, re.I)
    if not match:
        return ""

    doi = match.group(0).strip().rstrip(".,;:)]}")
    return doi.lower()


def safe_queue_slug(value: str) -> str:
    slug = re.sub(r"[^a-z0-9_-]+", "_", str(value or "").lower())
    slug = re.sub(r"[_-]{2,}", "_", slug).strip("_-")
    if not slug:
        raise ValueError("Queue name must contain letters or numbers.")
    return slug


def parse_bespoke_doi_csv(
    csv_bytes: bytes,
    *,
    doi_column: str,
    title_column: str | None = None,
    group_column: str | None = None,
    associated_dataset_column: str | None = None,
) -> dict:
    text = csv_bytes.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        raise ValueError("Uploaded CSV has no header.")
    if doi_column not in reader.fieldnames:
        raise ValueError(f"DOI column not found: {doi_column}")

    records, duplicates, invalid_rows = [], [], []
    seen = set()
    input_rows = 0
    for row_number, row in enumerate(reader, start=2):
        input_rows += 1
        doi = normalize_input_doi(row.get(doi_column, ""))
        if not doi:
            invalid_rows.append(row_number)
            continue
        if doi in seen:
            duplicates.append({"row": row_number, "doi": doi})
            continue
        seen.add(doi)
        records.append(
            BespokeDOIInput(
                doi=doi,
                title=_clean_optional(row.get(title_column)) if title_column else None,
                group=_clean_optional(row.get(group_column)) if group_column else None,
                input_row_number=row_number,
                associated_dataset_link=_clean_optional(row.get(associated_dataset_column)) if associated_dataset_column else None,
            )
        )
    return {
        "records": records,
        "input_rows": input_rows,
        "valid_rows": input_rows - len(invalid_rows),
        "unique_dois": len(records),
        "duplicates": duplicates,
        "invalid_rows": invalid_rows,
    }


def build_bespoke_assessment_queue(
    inputs: Sequence[BespokeDOIInput],
    *,
    population_name: str,
    output_path: str | Path,
    overwrite: bool = False,
) -> list[AssessmentQueueRecord]:
    output_path = Path(output_path)
    if output_path.exists() and not overwrite:
        raise FileExistsError(f"Queue already exists: {output_path}")
    slug = safe_queue_slug(population_name)
    queue = []
    seen = set()
    for position, item in enumerate(inputs, start=1):
        doi = normalize_input_doi(item.doi)
        if not doi or doi in seen:
            continue
        seen.add(doi)
        queue.append(
            AssessmentQueueRecord(
                corpus_id=f"bespoke:{slug}:{position}",
                openalex_id="",
                source_population=population_name,
                input_group=item.group,
                input_row_number=item.input_row_number,
                symplectic_associated_dataset_link=item.associated_dataset_link,
                doi=doi,
                title=item.title,
                landing_page_url=f"https://doi.org/{doi}",
                notes="Bespoke DOI queue; metadata will be resolved during assessment.",
            )
        )
    if not queue:
        raise ValueError("No valid unique DOIs were supplied.")
    save_queue(queue, output_path)
    reloaded = load_queue(output_path)
    if len(reloaded) != len(queue):
        raise ValueError("Saved bespoke queue failed row-count validation.")
    return reloaded

