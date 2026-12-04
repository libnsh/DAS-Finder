"""Queue-native Pass 2 DAS applicability runner.

Reads evidence persisted into AssessmentQueueRecord during Pass 1 and updates
only applicability classification/workflow fields. No network or cache access.
Dry-run is the default; use --write to persist results.
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import tempfile
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from applicability_classifier import classify_publication, validate_classification
from assessment.models import (
    APPLICABILITY_ASSESSED,
    APPLICABILITY_CLASSIFIER_VERSION,
    APPLICABILITY_EVIDENCE_INSUFFICIENT,
    APPLICABILITY_FINAL,
    APPLICABILITY_NOT_ASSESSED,
    APPLICABILITY_REVIEW_REQUIRED,
    APPLICABILITY_SCHEMA_VERSION,
    AssessmentQueueRecord,
)
from corpus.assessment_queue import load_queue, save_queue

MIN_TIER_B_TEXT_CHARS = 150
MIN_TIER_C_TEXT_CHARS = 500
MIN_TIER_C_SENTENCE_COUNT = 3
SAFE_METADATA_CLASSIFIERS = {"DATA_PAPER"}
HIGH_SPECIFICITY_EXCLUSIONS = {"EDITORIAL", "BOOK_REVIEW", "CORRECTION"}
BOILERPLATE_MARKERS = (
    "window.datalayer", "enable javascript", "cookie policy", "accept cookies",
    "sign in through your institution", "institutional access", "download citation",
    "export citation", "thank you for visiting", "browser version with limited support",
)
PASS2_MUTABLE_FIELDS = {
    "publication_type_raw", "publication_type_normalised", "research_subtype",
    "das_applicability", "applicability_reason", "applicability_evidence",
    "applicability_method", "applicability_confidence",
    "classification_review_required", "applicability_status",
    "applicability_schema_version", "applicability_classifier_version",
    "applicability_assessed_at",
}


@dataclass(frozen=True)
class ApplicabilityOutcome:
    row_number: int
    doi: Optional[str]
    title: Optional[str]
    action: str
    reason: str
    evidence_tier: Optional[str] = None
    evidence_source: Optional[str] = None
    classification: Optional[dict[str, Any]] = None
    error: Optional[str] = None


def _clean(value: Any) -> str:
    return " ".join(str(value or "").split()).strip()


def _text_length(value: Any) -> int:
    return len(_clean(value))


def _sentence_count(value: Any) -> int:
    text = _clean(value)
    if not text:
        return 0
    return sum(1 for part in re.split(r"(?<=[.!?])\s+", text) if len(part.strip()) >= 20)


def _boilerplate_marker_count(value: Any) -> int:
    text = _clean(value).casefold()
    return sum(marker in text for marker in BOILERPLATE_MARKERS)


def _publisher_type(record: AssessmentQueueRecord) -> Optional[str]:
    value = _clean(record.publisher_type_normalised)
    return value.upper() if value else None


def _has_safe_metadata_rule(record: AssessmentQueueRecord) -> bool:
    return _publisher_type(record) in SAFE_METADATA_CLASSIFIERS


def _tier_b_is_usable(record: AssessmentQueueRecord) -> bool:
    return (
        record.applicability_evidence_tier in {"A", "B"}
        and _text_length(record.applicability_text) >= MIN_TIER_B_TEXT_CHARS
    )


def _tier_c_is_usable(record: AssessmentQueueRecord) -> bool:
    return (
        record.applicability_evidence_tier == "C"
        and _text_length(record.applicability_text) >= MIN_TIER_C_TEXT_CHARS
        and _sentence_count(record.applicability_text) >= MIN_TIER_C_SENTENCE_COUNT
        and _boilerplate_marker_count(record.applicability_text) < 2
    )


def should_attempt_classification(record: AssessmentQueueRecord) -> bool:
    return any((_has_safe_metadata_rule(record), _tier_b_is_usable(record), _tier_c_is_usable(record)))


def insufficient_evidence_reason(record: AssessmentQueueRecord) -> str:
    tier = record.applicability_evidence_tier
    if tier is None:
        return "NO_PASS1_EVIDENCE"
    if tier == "D":
        return "PUBLISHER_TYPE_ONLY_NO_APPROVED_RULE"
    if tier == "E":
        return "TITLE_METADATA_ONLY"
    if tier == "F":
        return "NO_USABLE_EVIDENCE"
    if tier in {"A", "B"}:
        return "SECTION_TEXT_BELOW_THRESHOLD"
    if tier == "C":
        if _text_length(record.applicability_text) < MIN_TIER_C_TEXT_CHARS:
            return "GENERIC_TEXT_BELOW_LENGTH_THRESHOLD"
        if _sentence_count(record.applicability_text) < MIN_TIER_C_SENTENCE_COUNT:
            return "GENERIC_TEXT_BELOW_SENTENCE_THRESHOLD"
        if _boilerplate_marker_count(record.applicability_text) >= 2:
            return "GENERIC_TEXT_DOMINATED_BY_BOILERPLATE"
        return "GENERIC_TEXT_FAILED_EVIDENCE_GATE"
    return "INSUFFICIENT_EVIDENCE"


def _classifier_input(record: AssessmentQueueRecord) -> dict[str, Any]:
    return {
        "publication_type_raw": record.work_type,
        "publisher_type_normalised": record.publisher_type_normalised,
        "title": record.title,
        "abstract": None,
        "methods_text": record.applicability_text,
    }


def _apply_pilot_review_policy(classification: dict[str, Any]) -> dict[str, Any]:
    result = dict(classification)
    if result["applicability_confidence"] in {"MEDIUM", "LOW"}:
        result["classification_review_required"] = True
    if result["das_applicability"] in {"UNCLEAR", "NOT_NORMALLY_EXPECTED"}:
        result["classification_review_required"] = True
    validate_classification(result)
    return result


def _passes_exclusion_gate(record: AssessmentQueueRecord, classification: dict[str, Any]) -> bool:
    if _publisher_type(record) in HIGH_SPECIFICITY_EXCLUSIONS:
        return True
    return (
        record.applicability_evidence_tier in {"A", "B"}
        and classification["applicability_method"] == "TEXT_RULE"
        and classification["applicability_confidence"] == "HIGH"
        and classification["research_subtype"] in {"CONCEPTUAL_NON_EMPIRICAL", "NON_RESEARCH_OUTPUT"}
        and bool(_clean(classification["applicability_evidence"]))
    )


def classification_passes_gate(record: AssessmentQueueRecord, classification: dict[str, Any]) -> bool:
    applicability = classification["das_applicability"]
    if applicability == "EXPECTED":
        return classification["applicability_confidence"] in {"HIGH", "MEDIUM"}
    if applicability == "UNCLEAR":
        return should_attempt_classification(record)
    if applicability == "NOT_NORMALLY_EXPECTED":
        return _passes_exclusion_gate(record, classification)
    return False


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _clear_classification(record: AssessmentQueueRecord) -> None:
    for field in (
        "publication_type_raw", "publication_type_normalised", "research_subtype",
        "das_applicability", "applicability_reason", "applicability_evidence",
        "applicability_method", "applicability_confidence",
        "classification_review_required",
    ):
        setattr(record, field, None)


def _mark_evidence_insufficient(record: AssessmentQueueRecord) -> None:
    _clear_classification(record)
    record.applicability_status = APPLICABILITY_EVIDENCE_INSUFFICIENT
    record.applicability_schema_version = APPLICABILITY_SCHEMA_VERSION
    record.applicability_classifier_version = APPLICABILITY_CLASSIFIER_VERSION
    record.applicability_assessed_at = _now()


def _apply_classification(record: AssessmentQueueRecord, classification: dict[str, Any]) -> None:
    for field in (
        "publication_type_raw", "publication_type_normalised", "research_subtype",
        "das_applicability", "applicability_reason", "applicability_evidence",
        "applicability_method", "applicability_confidence",
        "classification_review_required",
    ):
        setattr(record, field, classification[field])
    record.applicability_schema_version = APPLICABILITY_SCHEMA_VERSION
    record.applicability_classifier_version = APPLICABILITY_CLASSIFIER_VERSION
    record.applicability_assessed_at = _now()
    record.applicability_status = (
        APPLICABILITY_REVIEW_REQUIRED
        if classification["classification_review_required"]
        else APPLICABILITY_ASSESSED
    )


def _assert_only_pass2_fields_changed(before: dict[str, Any], after: dict[str, Any]) -> None:
    unexpected = [
        (field, before[field], after[field])
        for field in before
        if field not in PASS2_MUTABLE_FIELDS and before[field] != after[field]
    ]
    if unexpected:
        raise RuntimeError(f"Pass 2 changed protected queue fields: {unexpected}")


def _eligible_for_processing(record: AssessmentQueueRecord, *, force: bool, force_final: bool) -> bool:
    status = record.applicability_status
    if status == APPLICABILITY_FINAL:
        return force_final
    if force:
        return status in {
            APPLICABILITY_NOT_ASSESSED, APPLICABILITY_EVIDENCE_INSUFFICIENT,
            APPLICABILITY_ASSESSED, APPLICABILITY_REVIEW_REQUIRED,
        }
    return status == APPLICABILITY_NOT_ASSESSED


def process_record(
    record: AssessmentQueueRecord,
    *,
    row_number: int,
    force: bool = False,
    force_final: bool = False,
    mutate: bool = False,
) -> ApplicabilityOutcome:
    common = dict(
        row_number=row_number, doi=record.doi, title=record.title,
        evidence_tier=record.applicability_evidence_tier,
        evidence_source=record.applicability_evidence_source,
    )
    if not _eligible_for_processing(record, force=force, force_final=force_final):
        return ApplicabilityOutcome(
            **common, action="SKIPPED",
            reason="FINAL_PROTECTED" if record.applicability_status == APPLICABILITY_FINAL else "STATUS_NOT_ELIGIBLE",
        )
    if not should_attempt_classification(record):
        reason = insufficient_evidence_reason(record)
        if mutate:
            before = record.to_dict()
            _mark_evidence_insufficient(record)
            _assert_only_pass2_fields_changed(before, record.to_dict())
        return ApplicabilityOutcome(**common, action="EVIDENCE_INSUFFICIENT", reason=reason)

    classification = _apply_pilot_review_policy(classify_publication(_classifier_input(record)))
    if not classification_passes_gate(record, classification):
        reason = "EXCLUSION_GATE_FAILED" if classification["das_applicability"] == "NOT_NORMALLY_EXPECTED" else "CLASSIFICATION_GATE_FAILED"
        if mutate:
            before = record.to_dict()
            _mark_evidence_insufficient(record)
            _assert_only_pass2_fields_changed(before, record.to_dict())
        return ApplicabilityOutcome(**common, action="EVIDENCE_INSUFFICIENT", reason=reason)

    validate_classification(classification)
    if mutate:
        before = record.to_dict()
        _apply_classification(record, classification)
        _assert_only_pass2_fields_changed(before, record.to_dict())
    return ApplicabilityOutcome(
        **common,
        action="REVIEW_REQUIRED" if classification["classification_review_required"] else "ASSESSED",
        reason="CLASSIFICATION_ACCEPTED",
        classification=classification,
    )


def _atomic_save(records: list[AssessmentQueueRecord], queue_path: Path) -> None:
    queue_path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(prefix=f".{queue_path.stem}_", suffix=".tmp", dir=str(queue_path.parent))
    os.close(fd)
    temporary_path = Path(temporary_name)
    try:
        save_queue(records, temporary_path)
        os.replace(temporary_path, queue_path)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()


def _backup_queue(queue_path: Path) -> Path:
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup_path = queue_path.with_name(f"{queue_path.stem}.before_applicability_pass2_{timestamp}{queue_path.suffix}")
    shutil.copy2(queue_path, backup_path)
    return backup_path


def run_applicability_batch(
    queue_path: str | Path,
    *,
    limit: Optional[int] = None,
    force: bool = False,
    force_final: bool = False,
    write: bool = False,
    save_every: int = 25,
) -> list[ApplicabilityOutcome]:
    queue_path = Path(queue_path)
    records = load_queue(queue_path)
    outcomes: list[ApplicabilityOutcome] = []
    examined = changed_since_save = 0
    backup_path: Optional[Path] = None

    for index, record in enumerate(records):
        if limit is not None and examined >= limit:
            break
        if not _eligible_for_processing(record, force=force, force_final=force_final):
            continue
        try:
            outcome = process_record(
                record, row_number=index + 2, force=force,
                force_final=force_final, mutate=write,
            )
        except Exception as exc:
            outcome = ApplicabilityOutcome(
                row_number=index + 2, doi=record.doi, title=record.title,
                action="ERROR", reason="PROCESSING_ERROR",
                evidence_tier=record.applicability_evidence_tier,
                evidence_source=record.applicability_evidence_source,
                error=f"{type(exc).__name__}: {exc}",
            )
        outcomes.append(outcome)
        examined += 1

        if write and outcome.action in {"ASSESSED", "REVIEW_REQUIRED", "EVIDENCE_INSUFFICIENT"}:
            if backup_path is None:
                backup_path = _backup_queue(queue_path)
                print(f"Backup: {backup_path}")
            changed_since_save += 1
            if changed_since_save >= save_every:
                _atomic_save(records, queue_path)
                changed_since_save = 0

    if write and changed_since_save:
        _atomic_save(records, queue_path)
    return outcomes


def print_summary(outcomes: list[ApplicabilityOutcome]) -> None:
    actions = Counter(o.action for o in outcomes)
    reasons = Counter(o.reason for o in outcomes)
    tiers = Counter(o.evidence_tier for o in outcomes if o.evidence_tier)
    classifications = [o.classification for o in outcomes if o.classification]
    applicability = Counter(c["das_applicability"] for c in classifications)
    confidence = Counter(c["applicability_confidence"] for c in classifications)

    print("\nApplicability Pass 2")
    print("--------------------")
    print(f"Records examined: {len(outcomes)}")
    for action in ("ASSESSED", "REVIEW_REQUIRED", "EVIDENCE_INSUFFICIENT", "ERROR"):
        print(f"{action}: {actions[action]}")
    print("\nEvidence tiers")
    for tier in sorted(tiers):
        print(f"  {tier}: {tiers[tier]}")
    print("\nApplicability")
    for value in ("EXPECTED", "NOT_NORMALLY_EXPECTED", "UNCLEAR"):
        print(f"  {value}: {applicability[value]}")
    print("\nConfidence")
    for value in ("HIGH", "MEDIUM", "LOW"):
        print(f"  {value}: {confidence[value]}")
    print("\nReasons")
    for reason, count in sorted(reasons.items()):
        print(f"  {reason}: {count}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run queue-native DAS applicability Pass 2.")
    parser.add_argument("--queue", required=True, type=Path)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--write", action="store_true", help="Persist results; default is dry-run.")
    parser.add_argument("--force", action="store_true", help="Reprocess non-final records.")
    parser.add_argument("--force-final", action="store_true", help="Allow reprocessing FINAL records; requires --force.")
    parser.add_argument("--save-every", type=int, default=25)
    args = parser.parse_args()
    if not args.queue.exists():
        parser.error(f"Queue does not exist: {args.queue}")
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be at least 1")
    if args.save_every < 1:
        parser.error("--save-every must be at least 1")
    if args.force_final and not args.force:
        parser.error("--force-final also requires --force")
    return args


def main() -> int:
    args = parse_args()
    print(f"Applicability Pass 2: {'WRITE' if args.write else 'DRY RUN'}")
    print(f"Queue: {args.queue}")
    outcomes = run_applicability_batch(
        args.queue, limit=args.limit, force=args.force,
        force_final=args.force_final, write=args.write,
        save_every=args.save_every,
    )
    print_summary(outcomes)
    return 1 if any(o.action == "ERROR" for o in outcomes) else 0


if __name__ == "__main__":
    raise SystemExit(main())
