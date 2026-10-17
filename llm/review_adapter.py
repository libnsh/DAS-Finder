"""Controlled bridge between deterministic DAS results and optional Qwen review.

This module records an advisory Qwen review. It deliberately does not replace
AssessmentQueueRecord.das_status or AssessmentQueueRecord.das_text.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from assessment.models import AssessmentQueueRecord
from llm.qwen_client import (
    QwenInvalidResponse,
    QwenUnavailable,
    configured_model,
    review_das_candidate,
)


ELIGIBLE_STATUSES = {"POSSIBLE_STATEMENT", "UNDETERMINED"}


@dataclass(frozen=True)
class ReviewRoutingDecision:
    eligible: bool
    reason: str
    candidate_text: Optional[str] = None


def route_for_qwen(record: AssessmentQueueRecord) -> ReviewRoutingDecision:
    """Decide whether one deterministic result is suitable for Qwen review."""
    if record.das_status not in ELIGIBLE_STATUSES:
        return ReviewRoutingDecision(
            False,
            f"status_not_eligible:{record.das_status}",
        )

    candidate_text = (record.das_text or "").strip()
    if not candidate_text:
        return ReviewRoutingDecision(
            False,
            "no_usable_candidate_text",
        )

    return ReviewRoutingDecision(
        True,
        f"review_{record.das_status.lower()}",
        candidate_text,
    )


def _snapshot_deterministic_result(record: AssessmentQueueRecord) -> None:
    """Preserve the first deterministic state presented to an LLM."""
    if record.pre_llm_das_status is None:
        record.pre_llm_das_status = record.das_status
    if record.pre_llm_das_text is None:
        record.pre_llm_das_text = record.das_text


def _clear_llm_result(record: AssessmentQueueRecord) -> None:
    record.llm_used = False
    record.llm_model = None
    record.llm_reason = None
    record.llm_recommended_status = None
    record.llm_evidence = None
    record.llm_confidence = None
    record.llm_error = None
    record.final_decision_method = "deterministic"


def apply_qwen_review(
    record: AssessmentQueueRecord,
    *,
    model: str = "",
    base_url: str = "http://localhost:11434",
    timeout: int = 120,
    force: bool = False,
) -> AssessmentQueueRecord:
    """Populate Qwen audit fields without changing authoritative DAS fields.

    The record is mutated and returned for convenient queue integration.
    A failed or unavailable optional review is recorded but never raises into
    the deterministic assessment runner.
    """
    routing = route_for_qwen(record)

    if not routing.eligible:
        if force:
            _clear_llm_result(record)
        record.llm_error = f"SKIPPED:{routing.reason}"
        return record

    if record.llm_used and not force:
        return record

    _snapshot_deterministic_result(record)
    _clear_llm_result(record)

    selected_model = configured_model(model)
    record.llm_used = True
    record.llm_model = selected_model or None
    record.llm_reason = routing.reason

    try:
        review = review_das_candidate(
            candidate_text=routing.candidate_text or "",
            deterministic_status=record.pre_llm_das_status or record.das_status,
            candidate_heading=record.das_heading,
            doi=record.doi,
            model=selected_model,
            base_url=base_url,
            timeout=timeout,
        )
    except (QwenUnavailable, QwenInvalidResponse, ValueError) as exc:
        record.llm_error = f"{type(exc).__name__}: {exc}"
        record.final_decision_method = "deterministic_llm_review_failed"
        return record

    record.llm_recommended_status = review.recommended_status
    record.llm_evidence = review.evidence_text or None
    record.llm_confidence = review.confidence
    record.llm_reason = review.reason
    record.llm_error = None
    record.final_decision_method = "deterministic_plus_llm_review"

    # Deliberately unchanged:
    # record.das_status
    # record.das_text
    # record.undetermined_reason
    return record
