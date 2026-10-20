"""Persistent single-record and batch runner for DAS Finder v5 assessment queues."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Callable, Optional

from assessment.adapter import assess_record
from assessment.models import AssessmentQueueRecord
from assessment.status import NOT_ASSESSED, ASSESSMENT_FAILED, RETRIEVAL_FAILED
from corpus.assessment_queue import load_queue, save_queue, queue_summary


def _atomic_save(queue, queue_csv: str | Path) -> Path:
    """Write the whole queue to a temporary file, then atomically replace the target."""
    queue_csv = Path(queue_csv)
    queue_csv.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=queue_csv.stem + "_", suffix=".tmp", dir=str(queue_csv.parent))
    os.close(fd)
    tmp = Path(name)
    try:
        save_queue(queue, tmp)
        tmp.replace(queue_csv)
    finally:
        if tmp.exists():
            tmp.unlink()
    return queue_csv


def find_record(queue: list[AssessmentQueueRecord], *, openalex_id: str | None = None, doi: str | None = None) -> tuple[int, AssessmentQueueRecord]:
    if not openalex_id and not doi:
        raise ValueError("Provide openalex_id or doi.")
    matches = []
    for index, record in enumerate(queue):
        if openalex_id and record.openalex_id == openalex_id:
            matches.append((index, record))
        elif doi and record.doi and record.doi.lower() == doi.lower():
            matches.append((index, record))
    if not matches:
        raise KeyError(f"No queue record found for openalex_id={openalex_id!r}, doi={doi!r}")
    if len(matches) != 1:
        raise ValueError(f"Expected one queue record, found {len(matches)}.")
    return matches[0]


def run_one(queue_csv: str | Path, process_one: Callable, *, openalex_id: str | None = None, doi: str | None = None, key: str = "", email: str = "", force: bool = False, progress: Optional[Callable[[str], None]] = None, detector_version: str = "v4-engine") -> AssessmentQueueRecord:
    queue = load_queue(queue_csv)
    index, record = find_record(queue, openalex_id=openalex_id, doi=doi)
    updated = assess_record(record, process_one, key=key, email=email, force=force, progress=progress, detector_version=detector_version)
    queue[index] = updated
    _atomic_save(queue, queue_csv)
    return updated


def pending_indices(queue: list[AssessmentQueueRecord], *, retry_failed: bool = False, retry_retrieval_failed: bool = False) -> list[int]:
    indices = []
    for index, record in enumerate(queue):
        eligible = record.assessment_status == NOT_ASSESSED
        if retry_failed and record.assessment_status == ASSESSMENT_FAILED:
            eligible = True
        if retry_retrieval_failed and (
            record.retrieval_status == RETRIEVAL_FAILED
            or record.undetermined_reason in {"RETRIEVAL_FAILED", "NO_RETRIEVABLE_SOURCE"}
        ):
            eligible = True
        if eligible:
            indices.append(index)
    return indices


def run_batch(
    queue_csv: str | Path,
    process_one: Callable,
    *,
    limit: int | None = None,
    key: str = "",
    email: str = "",
    force: bool = False,
    retry_failed: bool = False,
    retry_retrieval_failed: bool = False,
    retry_only: bool = False,
    progress: Optional[Callable[[str], None]] = None,
    after_record: Optional[Callable[[list[AssessmentQueueRecord], AssessmentQueueRecord, int, int], None]] = None,
    detector_version: str = "v4-engine",
) -> dict:
    """Process selected records and save the queue after every article."""
    if limit is not None and limit < 1:
        raise ValueError("limit must be >= 1 or None.")
    queue = load_queue(queue_csv)
    if retry_only:
        indices = [
            i for i, record in enumerate(queue)
            if (retry_failed and record.assessment_status == ASSESSMENT_FAILED)
            or (
                retry_retrieval_failed
                and (
                    record.retrieval_status == RETRIEVAL_FAILED
                    or record.undetermined_reason in {"RETRIEVAL_FAILED", "NO_RETRIEVABLE_SOURCE"}
                )
            )
        ]
    else:
        indices = pending_indices(queue, retry_failed=retry_failed, retry_retrieval_failed=retry_retrieval_failed)
    if limit is not None:
        indices = indices[:limit]

    processed = 0
    for position, index in enumerate(indices, start=1):
        record = queue[index]
        if progress:
            progress(f"{position}/{len(indices)} | {record.doi or record.openalex_id} | attempt {record.assessment_attempts + 1}")
        queue[index] = assess_record(record, process_one, key=key, email=email, force=force, progress=progress, detector_version=detector_version)
        _atomic_save(queue, queue_csv)
        processed += 1
        if after_record:
            after_record(queue, queue[index], processed, len(indices))

    summary = queue_summary(queue)
    summary["processed_this_run"] = processed
    summary["retrieval_failed_remaining"] = sum((r.retrieval_status == RETRIEVAL_FAILED or r.undetermined_reason in {"RETRIEVAL_FAILED", "NO_RETRIEVABLE_SOURCE"}) for r in queue)
    summary["assessment_failed_remaining"] = sum(r.assessment_status == ASSESSMENT_FAILED for r in queue)
    summary["not_assessed_remaining"] = sum(r.assessment_status == NOT_ASSESSED for r in queue)
    return summary


def get_queue_summary(queue_csv: str | Path) -> dict:
    return queue_summary(load_queue(queue_csv))
