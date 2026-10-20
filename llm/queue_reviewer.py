"""Resumable Qwen review runner for an existing DAS Finder assessment queue.

This is a second-stage, advisory pass. It never changes deterministic
``das_status``, ``das_text``, ``undetermined_reason``, or availability flags.
The queue is atomically saved after every attempted review.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Callable, Optional

from corpus.assessment_queue import load_queue, save_queue
from llm.review_adapter import apply_qwen_review, route_for_qwen


DEFAULT_MODEL = "qwen3:4b-instruct"


def _atomic_save(queue, queue_csv: str | Path) -> Path:
    """Write a complete queue to a sibling temporary file, then replace it."""
    target = Path(queue_csv)
    temporary = target.with_name(f".{target.name}.qwen-review.tmp")
    try:
        save_queue(queue, temporary)
        temporary.replace(target)
    finally:
        if temporary.exists():
            temporary.unlink()
    return target


def is_successfully_reviewed(record) -> bool:
    return bool(
        record.llm_used
        and not record.llm_error
        and record.llm_recommended_status
        and record.llm_confidence
        and record.final_decision_method
        == "deterministic_plus_llm_review"
    )


def eligible_indices(
    queue,
    *,
    retry_errors: bool = False,
    force_all: bool = False,
) -> list[int]:
    """Return records suitable for candidate-level Qwen review.

    Routing remains conservative: POSSIBLE_STATEMENT and UNDETERMINED records
    require non-empty ``das_text``. Successful reviews are skipped unless
    ``force_all`` is true. Error rows are selected only for ``retry_errors``.
    """
    indices = []
    for index, record in enumerate(queue):
        routing = route_for_qwen(record)
        if not routing.eligible:
            continue
        if force_all:
            indices.append(index)
            continue
        if record.llm_error:
            if retry_errors:
                indices.append(index)
            continue
        if is_successfully_reviewed(record):
            continue
        indices.append(index)
    return indices


def qwen_queue_summary(queue) -> dict:
    eligible = sum(route_for_qwen(record).eligible for record in queue)
    successful = sum(is_successfully_reviewed(record) for record in queue)
    errors = sum(bool(record.llm_error) for record in queue)
    unreviewed_eligible = sum(
        route_for_qwen(record).eligible
        and not is_successfully_reviewed(record)
        and not record.llm_error
        for record in queue
    )
    return {
        "total": len(queue),
        "eligible": eligible,
        "successful": successful,
        "errors": errors,
        "unreviewed_eligible": unreviewed_eligible,
    }


def run_qwen_queue(
    queue_csv: str | Path,
    *,
    limit: int | None = None,
    model: str = "",
    base_url: str = "http://localhost:11434",
    timeout: int = 300,
    retry_errors: bool = False,
    force_all: bool = False,
    progress: Optional[Callable[[str], None]] = None,
    after_record: Optional[Callable[[object, int, int], None]] = None,
) -> dict:
    """Review eligible queue rows and persist after every attempt.

    ``retry_errors=True`` selects only failed Qwen reviews in addition to any
    as-yet unreviewed rows. ``force_all=True`` re-reviews every eligible row.
    """
    if limit is not None and limit < 1:
        raise ValueError("limit must be >= 1 or None")
    if timeout < 1:
        raise ValueError("timeout must be >= 1 second")

    queue_csv = Path(queue_csv)
    queue = load_queue(queue_csv)
    indices = eligible_indices(
        queue,
        retry_errors=retry_errors,
        force_all=force_all,
    )
    if retry_errors and not force_all:
        indices = [i for i in indices if bool(queue[i].llm_error)]
    if limit is not None:
        indices = indices[:limit]

    selected_model = (model or os.getenv("QWEN_MODEL", DEFAULT_MODEL)).strip()
    processed = 0

    for position, index in enumerate(indices, start=1):
        record = queue[index]
        identity = record.doi or record.openalex_id or record.corpus_id
        original = {
            "das_status": record.das_status,
            "das_text": record.das_text,
            "undetermined_reason": record.undetermined_reason,
            "openly_available": record.openly_available,
            "available_on_request": record.available_on_request,
            "not_publicly_available": record.not_publicly_available,
            "contained_in_article_or_supplement": record.contained_in_article_or_supplement,
            "contained_in_supplement": record.contained_in_supplement,
            "code_available": record.code_available,
            "other_access": record.other_access,
        }

        if progress:
            progress(f"Qwen {position}/{len(indices)}: {identity}")

        apply_qwen_review(
            record,
            model=selected_model,
            base_url=base_url,
            timeout=timeout,
            force=True,
        )

        for field, expected in original.items():
            if getattr(record, field) != expected:
                raise RuntimeError(
                    f"SAFETY FAILURE: Qwen changed authoritative field {field} "
                    f"for {identity}. Queue was not saved."
                )

        _atomic_save(queue, queue_csv)
        processed += 1
        if after_record:
            after_record(record, position, len(indices))

    summary = qwen_queue_summary(queue)
    summary["processed_this_run"] = processed
    summary["selected_this_run"] = len(indices)
    return summary
