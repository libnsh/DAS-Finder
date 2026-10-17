"""
Validation and provenance utilities for the DAS Finder v5 corpus
and assessment queue.

This module verifies that an assessment queue faithfully represents
the frozen source corpus from which it was created.
"""

from __future__ import annotations

import csv
import hashlib
import json
import sys

from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

from assessment.models import AssessmentQueueRecord
from assessment.status import (
    NOT_ASSESSED,
    NOT_ATTEMPTED,
    DAS_NOT_ASSESSED,
)

from corpus.assessment_queue import (
    load_corpus_rows,
    load_queue,
)


# ---------------------------------------------------------------------
# CSV configuration
#
# OpenAlex authorship fields can be very large.
# ---------------------------------------------------------------------

_csv_limit = sys.maxsize

while True:
    try:
        csv.field_size_limit(_csv_limit)
        break
    except OverflowError:
        _csv_limit //= 10


# ---------------------------------------------------------------------
# File fingerprint
# ---------------------------------------------------------------------

def sha256_file(
    file_path: str | Path,
    chunk_size: int = 1024 * 1024,
) -> str:
    """
    Return the SHA-256 fingerprint of a file.

    The file is streamed rather than loaded entirely into memory.
    """
    file_path = Path(file_path)

    if not file_path.exists():
        raise FileNotFoundError(
            f"File does not exist: {file_path}"
        )

    digest = hashlib.sha256()

    with file_path.open("rb") as handle:
        while True:
            chunk = handle.read(chunk_size)

            if not chunk:
                break

            digest.update(chunk)

    return digest.hexdigest()


# ---------------------------------------------------------------------
# Normalisation helpers
# ---------------------------------------------------------------------

def _normalise_optional(value):
    """
    Normalise blank values for comparison.
    """
    if value is None:
        return None

    value = str(value).strip()

    return value if value else None


def _normalise_year(value):
    """
    Normalise publication year for comparison.
    """
    value = _normalise_optional(value)

    if value is None:
        return None

    return int(value)


# ---------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------

def validate_queue_against_corpus(
    corpus_rows: Sequence[dict],
    queue: Sequence[AssessmentQueueRecord],
) -> dict:
    """
    Verify that the queue faithfully preserves the corpus population.

    Checks:

    * record counts
    * unique OpenAlex IDs
    * identical OpenAlex ID populations
    * DOI preservation
    * title preservation
    * publication year preservation
    * initial assessment state
    * initial retrieval state
    * initial DAS state

    Returns a validation summary.

    Raises ValueError if any validation check fails.
    """

    if not corpus_rows:
        raise ValueError(
            "Source corpus is empty."
        )

    if not queue:
        raise ValueError(
            "Assessment queue is empty."
        )

    corpus_by_id = {}
    duplicate_corpus_ids = set()

    for row in corpus_rows:
        openalex_id = _normalise_optional(
            row.get("openalex_id")
        )

        if not openalex_id:
            raise ValueError(
                "Source corpus contains a missing OpenAlex ID."
            )

        if openalex_id in corpus_by_id:
            duplicate_corpus_ids.add(openalex_id)

        corpus_by_id[openalex_id] = row

    if duplicate_corpus_ids:
        raise ValueError(
            "Source corpus contains duplicate OpenAlex IDs."
        )

    queue_by_id = {}
    duplicate_queue_ids = set()

    for record in queue:
        if record.openalex_id in queue_by_id:
            duplicate_queue_ids.add(
                record.openalex_id
            )

        queue_by_id[
            record.openalex_id
        ] = record

    if duplicate_queue_ids:
        raise ValueError(
            "Assessment queue contains duplicate OpenAlex IDs."
        )

    corpus_ids = set(corpus_by_id)
    queue_ids = set(queue_by_id)

    missing_from_queue = corpus_ids - queue_ids
    additional_in_queue = queue_ids - corpus_ids

    # -------------------------------------------------------------
    # Metadata integrity
    # -------------------------------------------------------------

    doi_mismatches = []
    title_mismatches = []
    year_mismatches = []

    for openalex_id in corpus_ids & queue_ids:

        corpus_row = corpus_by_id[openalex_id]
        queue_record = queue_by_id[openalex_id]

        corpus_doi = _normalise_optional(
            corpus_row.get("doi")
        )

        if corpus_doi != queue_record.doi:
            doi_mismatches.append(openalex_id)

        corpus_title = _normalise_optional(
            corpus_row.get("title")
        )

        if corpus_title != queue_record.title:
            title_mismatches.append(openalex_id)

        corpus_year = _normalise_year(
            corpus_row.get("publication_year")
        )

        if (
            corpus_year
            != queue_record.publication_year
        ):
            year_mismatches.append(openalex_id)

    # -------------------------------------------------------------
    # Starting workflow state
    # -------------------------------------------------------------

    unexpected_assessment_status = [
        record.openalex_id
        for record in queue
        if record.assessment_status
        != NOT_ASSESSED
    ]

    unexpected_retrieval_status = [
        record.openalex_id
        for record in queue
        if record.retrieval_status
        != NOT_ATTEMPTED
    ]

    unexpected_das_status = [
        record.openalex_id
        for record in queue
        if record.das_status
        != DAS_NOT_ASSESSED
    ]

    # -------------------------------------------------------------
    # Summary
    # -------------------------------------------------------------

    summary = {
        "corpus_records": len(corpus_rows),
        "queue_records": len(queue),

        "corpus_unique_openalex_ids":
            len(corpus_ids),

        "queue_unique_openalex_ids":
            len(queue_ids),

        "missing_from_queue":
            len(missing_from_queue),

        "additional_in_queue":
            len(additional_in_queue),

        "duplicate_corpus_ids":
            len(duplicate_corpus_ids),

        "duplicate_queue_ids":
            len(duplicate_queue_ids),

        "doi_mismatches":
            len(doi_mismatches),

        "title_mismatches":
            len(title_mismatches),

        "publication_year_mismatches":
            len(year_mismatches),

        "unexpected_assessment_status":
            len(unexpected_assessment_status),

        "unexpected_retrieval_status":
            len(unexpected_retrieval_status),

        "unexpected_das_status":
            len(unexpected_das_status),

        "with_doi": sum(
            record.doi is not None
            for record in queue
        ),

        "without_doi": sum(
            record.doi is None
            for record in queue
        ),
    }

    # -------------------------------------------------------------
    # Determine overall validation state
    # -------------------------------------------------------------

    failures = {
        key: value
        for key, value in summary.items()
        if key
        in {
            "missing_from_queue",
            "additional_in_queue",
            "duplicate_corpus_ids",
            "duplicate_queue_ids",
            "doi_mismatches",
            "title_mismatches",
            "publication_year_mismatches",
            "unexpected_assessment_status",
            "unexpected_retrieval_status",
            "unexpected_das_status",
        }
        and value != 0
    }

    if len(corpus_rows) != len(queue):
        failures[
            "record_count_mismatch"
        ] = {
            "corpus": len(corpus_rows),
            "queue": len(queue),
        }

    summary["valid"] = not bool(failures)

    if failures:
        raise ValueError(
            "Assessment queue validation failed: "
            + json.dumps(
                failures,
                indent=2,
            )
        )

    return summary


# ---------------------------------------------------------------------
# Assessment manifest
# ---------------------------------------------------------------------

def create_assessment_manifest(
    corpus_csv: str | Path,
    queue_csv: str | Path,
    das_finder_version: str = "5.0-alpha",
    queue_schema_version: str = "1.0",
) -> dict:
    """
    Validate the persisted queue and create its provenance manifest.
    """

    corpus_csv = Path(corpus_csv)
    queue_csv = Path(queue_csv)

    corpus_rows = load_corpus_rows(
        corpus_csv
    )

    queue = load_queue(
        queue_csv
    )

    validation = validate_queue_against_corpus(
        corpus_rows,
        queue,
    )

    corpus_ids = {
        row["corpus_id"]
        for row in corpus_rows
        if row.get("corpus_id")
    }

    if len(corpus_ids) != 1:
        raise ValueError(
            "Expected exactly one corpus_id in "
            f"the source corpus, found {len(corpus_ids)}."
        )

    corpus_id = next(iter(corpus_ids))

    manifest = {
        "assessment_id":
            f"{corpus_id}_das",

        "corpus_id":
            corpus_id,

        "source_corpus":
            corpus_csv.name,

        "source_corpus_sha256":
            sha256_file(corpus_csv),

        "assessment_queue":
            queue_csv.name,

        "assessment_queue_sha256":
            sha256_file(queue_csv),

        "corpus_records":
            validation["corpus_records"],

        "queue_records":
            validation["queue_records"],

        "with_doi":
            validation["with_doi"],

        "without_doi":
            validation["without_doi"],

        "validation":
            validation,

        "queue_schema_version":
            queue_schema_version,

        "das_finder_version":
            das_finder_version,

        "created_at":
            datetime.now(
                timezone.utc
            ).isoformat(),
    }

    return manifest


def save_assessment_manifest(
    manifest: dict,
    output_json: str | Path,
) -> Path:
    """
    Save an assessment manifest as formatted JSON.
    """

    output_json = Path(output_json)

    output_json.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    output_json.write_text(
        json.dumps(
            manifest,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    return output_json