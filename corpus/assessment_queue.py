"""Assessment queue builder and persistence for DAS Finder v5."""
from __future__ import annotations

import csv
import sys
from dataclasses import fields
from pathlib import Path
from typing import Iterable, Sequence

from assessment.models import AssessmentQueueRecord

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
        legacy_optional_fields = {'undetermined_reason', 'pre_llm_das_status', 'pre_llm_das_text', 'llm_used', 'llm_model', 'llm_reason', 'llm_recommended_status', 'llm_evidence', 'llm_confidence', 'llm_error', 'final_decision_method'}
        missing = (set(QUEUE_FIELDNAMES) - legacy_optional_fields) - set(reader.fieldnames)
        if missing:
            raise ValueError("Assessment queue is missing fields: " + ", ".join(sorted(missing)))

        for row in reader:
            records.append(AssessmentQueueRecord(
                corpus_id=row["corpus_id"],
                openalex_id=row["openalex_id"],
                doi=_clean_optional(row["doi"]),
                title=_clean_optional(row["title"]),
                publication_year=_parse_year(row["publication_year"]),
                publication_date=_clean_optional(row["publication_date"]),
                source_title=_clean_optional(row["source_title"]),
                publisher=_clean_optional(row["publisher"]),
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
            ))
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
