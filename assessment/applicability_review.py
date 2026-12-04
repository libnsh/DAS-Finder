"""Pass 3 review/finalisation API for DAS applicability decisions."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from applicability_classifier import validate_classification
from assessment.models import (
    APPLICABILITY_FINAL,
    APPLICABILITY_REVIEW_METHODS,
    APPLICABILITY_REVIEW_REQUIRED,
    AssessmentQueueRecord,
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _clean(value: Optional[str]) -> str:
    return str(value or "").strip()


def _classification_dict(record: AssessmentQueueRecord) -> dict:
    return {
        "publication_type_raw": record.publication_type_raw,
        "publication_type_normalised": record.publication_type_normalised,
        "research_subtype": record.research_subtype,
        "das_applicability": record.das_applicability,
        "applicability_reason": record.applicability_reason,
        "applicability_evidence": record.applicability_evidence,
        "applicability_method": record.applicability_method,
        "applicability_confidence": record.applicability_confidence,
        "classification_review_required": record.classification_review_required,
    }


def _require_reviewable(record: AssessmentQueueRecord) -> None:
    if record.applicability_status != APPLICABILITY_REVIEW_REQUIRED:
        raise ValueError(
            "Applicability review requires applicability_status=REVIEW_REQUIRED; "
            f"got {record.applicability_status!r}."
        )


def _validate_review_method(method: str) -> None:
    if method not in APPLICABILITY_REVIEW_METHODS:
        raise ValueError(f"Invalid applicability review method: {method!r}")


def preserve_pre_review_decision(record: AssessmentQueueRecord) -> None:
    """Write-once snapshot of the original automated Pass 2 decision."""
    snapshot_fields = (
        "pre_review_research_subtype",
        "pre_review_das_applicability",
        "pre_review_applicability_reason",
        "pre_review_applicability_evidence",
        "pre_review_applicability_method",
        "pre_review_applicability_confidence",
    )
    if any(getattr(record, field) is not None for field in snapshot_fields):
        return
    record.pre_review_research_subtype = record.research_subtype
    record.pre_review_das_applicability = record.das_applicability
    record.pre_review_applicability_reason = record.applicability_reason
    record.pre_review_applicability_evidence = record.applicability_evidence
    record.pre_review_applicability_method = record.applicability_method
    record.pre_review_applicability_confidence = record.applicability_confidence


def _finish_review(record: AssessmentQueueRecord, *, method: str, reason: str) -> None:
    _validate_review_method(method)
    reason = _clean(reason)
    if not reason:
        raise ValueError("review_reason is required.")
    # Frozen v1 requires UNCLEAR classifications to retain
    # classification_review_required=True even after workflow review is final.
    # FINAL records are operationally closed by applicability_status, not by
    # forcing the frozen-v1 review flag false.
    record.classification_review_required = (
        True if record.das_applicability == "UNCLEAR" else False
    )
    record.applicability_status = APPLICABILITY_FINAL
    record.applicability_review_method = method
    record.applicability_review_reason = reason
    record.applicability_reviewed_at = _now()


def accept_applicability(
    record: AssessmentQueueRecord,
    *,
    review_reason: str,
    review_method: str = "MANUAL",
) -> AssessmentQueueRecord:
    """Accept the automated Pass 2 decision unchanged and finalise it."""
    _require_reviewable(record)
    _validate_review_method(review_method)
    if not _clean(review_reason):
        raise ValueError("review_reason is required.")
    preserve_pre_review_decision(record)
    _finish_review(record, method=review_method, reason=review_reason)
    validate_classification(_classification_dict(record))
    return record


def amend_applicability(
    record: AssessmentQueueRecord,
    *,
    research_subtype: str,
    das_applicability: str,
    reason: str,
    evidence: str,
    confidence: str,
    review_reason: str,
    review_method: str = "MANUAL",
) -> AssessmentQueueRecord:
    """Replace the automated result with an authoritative reviewed decision."""
    _require_reviewable(record)
    _validate_review_method(review_method)
    reason = _clean(reason)
    evidence = _clean(evidence)
    review_reason = _clean(review_reason)
    if not reason:
        raise ValueError("reason is required.")
    if not evidence:
        raise ValueError("evidence is required.")
    if not review_reason:
        raise ValueError("review_reason is required.")

    preserve_pre_review_decision(record)
    classification = {
        "publication_type_raw": record.publication_type_raw,
        "publication_type_normalised": record.publication_type_normalised,
        "research_subtype": research_subtype,
        "das_applicability": das_applicability,
        "applicability_reason": reason,
        "applicability_evidence": evidence,
        "applicability_method": "MANUAL" if review_method == "MANUAL" else "LLM_REVIEW",
        "applicability_confidence": confidence,
        "classification_review_required": False,
    }
    validate_classification(classification)
    for field, value in classification.items():
        setattr(record, field, value)
    _finish_review(record, method=review_method, reason=review_reason)
    validate_classification(_classification_dict(record))
    return record


def confirm_unclear(
    record: AssessmentQueueRecord,
    *,
    review_reason: str,
    review_method: str = "MANUAL",
) -> AssessmentQueueRecord:
    """Finalise an UNCLEAR decision after review without forcing a binary answer."""
    _require_reviewable(record)
    if record.das_applicability != "UNCLEAR":
        raise ValueError("confirm_unclear requires das_applicability=UNCLEAR.")
    preserve_pre_review_decision(record)
    _finish_review(record, method=review_method, reason=review_reason)
    validate_classification(_classification_dict(record))
    return record
