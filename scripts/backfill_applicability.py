"""Read-only-by-default DAS applicability backfill for existing assessment queues.

This script never imports or invokes the DAS retrieval pipeline. It classifies
only records that pass conservative evidence thresholds using queue metadata and
existing cache_v5/results JSON.

Examples
--------
Dry-run the first 100 evidence-supported records::

    python -m scripts.backfill_applicability \
        --queue data/leeds_2025_assessment_queue.csv \
        --cached-only --limit 100

Write classifications to a copied queue::

    python -m scripts.backfill_applicability \
        --queue data/leeds_2025_applicability_pilot.csv \
        --cached-only --limit 100 --write --save-every 10 \
        --report data/leeds_2025_applicability_pilot_report.csv
"""
from __future__ import annotations

import argparse
import csv
import os
import re
import shutil
import tempfile
from collections import Counter
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Optional

from applicability_classifier import classify_publication, validate_classification
from assessment.models import AssessmentQueueRecord
from cache_store import load_result
from corpus.assessment_queue import load_queue, save_queue
from openalex_client import normalize_doi


MIN_CLASSIFICATION_PREVIEW_CHARS = 150
MIN_GENERIC_PREVIEW_CHARS = 500
MIN_GENERIC_SENTENCE_COUNT = 3

SAFE_METADATA_CLASSIFIERS = {"DATA_PAPER"}
INFORMATIVE_PUBLISHER_TYPES = {
    "RESEARCH_ARTICLE", "REVIEW_ARTICLE", "SYSTEMATIC_REVIEW",
    "CONFERENCE_PAPER", "METHODS_ARTICLE", "DATA_PAPER", "PROTOCOL",
    "EDITORIAL", "COMMENTARY", "LETTER", "BOOK_CHAPTER", "BOOK_REVIEW",
    "CORRECTION", "OTHER",
}
GENERIC_PUBLISHER_TYPES = {
    "", "ARTICLE", "JOURNAL_ARTICLE", "JOURNAL-ARTICLE", "TEXT",
    "OTHER_GENERIC", "SCHOLARLYARTICLE",
}
HIGH_SPECIFICITY_NON_RESEARCH_TYPES = {"EDITORIAL", "BOOK_REVIEW", "CORRECTION"}

BOILERPLATE_MARKERS = (
    "window.datalayer", "javascript", "enable javascript", "cookie policy",
    "accept cookies", "log in", "sign in", "institutional access",
    "download citation", "export citation", "thank you for visiting",
    "browser version with limited support",
)

APPLICABILITY_FIELDS = (
    "publication_type_raw",
    "publication_type_normalised",
    "research_subtype",
    "das_applicability",
    "applicability_reason",
    "applicability_evidence",
    "applicability_method",
    "applicability_confidence",
    "classification_review_required",
)

REPORT_FIELDS = (
    "row_number", "corpus_id", "openalex_id", "doi", "title", "action",
    "reason", "evidence_tier", "evidence_source", "cached_result",
    "publisher_type_normalised", "research_subtype", "das_applicability",
    "applicability_method", "applicability_confidence",
    "classification_review_required", "applicability_reason",
    "applicability_evidence", "error",
)


@dataclass(frozen=True)
class ApplicabilityEvidence:
    publisher_type_normalised: Optional[str] = None
    publisher_type_raw: Optional[str] = None
    classification_text_preview: Optional[str] = None
    extracted_text_preview: Optional[str] = None
    title: Optional[str] = None
    work_type: Optional[str] = None
    cached_result: bool = False
    cache_error: Optional[str] = None


@dataclass(frozen=True)
class BackfillOutcome:
    row_number: int
    corpus_id: str
    openalex_id: str
    doi: Optional[str]
    title: Optional[str]
    action: str
    reason: str
    evidence_tier: Optional[str] = None
    evidence_source: Optional[str] = None
    cached_result: bool = False
    classification: Optional[dict[str, Any]] = None
    error: Optional[str] = None

    def report_row(self) -> dict[str, Any]:
        classification = self.classification or {}
        row = {
            "row_number": self.row_number,
            "corpus_id": self.corpus_id,
            "openalex_id": self.openalex_id,
            "doi": self.doi,
            "title": self.title,
            "action": self.action,
            "reason": self.reason,
            "evidence_tier": self.evidence_tier,
            "evidence_source": self.evidence_source,
            "cached_result": self.cached_result,
            "error": self.error,
        }
        for field in APPLICABILITY_FIELDS:
            row[field] = classification.get(field)
        return {field: row.get(field) for field in REPORT_FIELDS}


def clean_text(value: Any) -> str:
    return " ".join(str(value or "").split()).strip()


def text_length(value: Any) -> int:
    return len(clean_text(value))


def sentence_count(value: Any) -> int:
    text = clean_text(value)
    if not text:
        return 0
    return sum(
        1 for part in re.split(r"(?<=[.!?])\s+", text)
        if len(part.strip()) >= 20
    )


def normalised_publisher_type(evidence: ApplicabilityEvidence) -> Optional[str]:
    value = clean_text(evidence.publisher_type_normalised)
    return value.upper() if value else None


def has_safe_publisher_rule(evidence: ApplicabilityEvidence) -> bool:
    return normalised_publisher_type(evidence) in SAFE_METADATA_CLASSIFIERS


def has_informative_publisher_type(evidence: ApplicabilityEvidence) -> bool:
    value = normalised_publisher_type(evidence)
    return value is not None and value in INFORMATIVE_PUBLISHER_TYPES


def has_only_generic_publisher_type(evidence: ApplicabilityEvidence) -> bool:
    value = normalised_publisher_type(evidence)
    return value is not None and value in GENERIC_PUBLISHER_TYPES


def has_classification_preview(evidence: ApplicabilityEvidence) -> bool:
    return text_length(evidence.classification_text_preview) >= MIN_CLASSIFICATION_PREVIEW_CHARS


def boilerplate_marker_count(value: Any) -> int:
    text = clean_text(value).casefold()
    return sum(marker in text for marker in BOILERPLATE_MARKERS)


def looks_like_substantive_generic_text(evidence: ApplicabilityEvidence) -> bool:
    if text_length(evidence.extracted_text_preview) < MIN_GENERIC_PREVIEW_CHARS:
        return False
    if sentence_count(evidence.extracted_text_preview) < MIN_GENERIC_SENTENCE_COUNT:
        return False
    if boilerplate_marker_count(evidence.extracted_text_preview) >= 2:
        return False
    return True


def has_meaningful_evidence(evidence: ApplicabilityEvidence) -> bool:
    if evidence.cache_error:
        return False
    return any((
        has_safe_publisher_rule(evidence),
        has_classification_preview(evidence),
        looks_like_substantive_generic_text(evidence),
        has_informative_publisher_type(evidence),
    ))


def should_attempt_classification(evidence: ApplicabilityEvidence) -> bool:
    if evidence.cache_error:
        return False
    return any((
        has_safe_publisher_rule(evidence),
        has_classification_preview(evidence),
        looks_like_substantive_generic_text(evidence),
    ))


def should_leave_unclassified(evidence: ApplicabilityEvidence) -> bool:
    return not should_attempt_classification(evidence)


def can_store_unclear(evidence: ApplicabilityEvidence) -> bool:
    return should_attempt_classification(evidence) and has_meaningful_evidence(evidence)


def evidence_tier(evidence: ApplicabilityEvidence) -> str:
    if evidence.cache_error:
        return "F_ERROR"
    if has_safe_publisher_rule(evidence) and has_classification_preview(evidence):
        return "A"
    if has_classification_preview(evidence):
        return "B"
    if looks_like_substantive_generic_text(evidence):
        return "C"
    if has_informative_publisher_type(evidence):
        return "D"
    if clean_text(evidence.title) or clean_text(evidence.work_type):
        return "E"
    return "F"


def evidence_source(evidence: ApplicabilityEvidence) -> Optional[str]:
    if has_safe_publisher_rule(evidence):
        return "PUBLISHER_RULE"
    if has_classification_preview(evidence):
        return "CLASSIFICATION_PREVIEW"
    if looks_like_substantive_generic_text(evidence):
        return "GENERIC_PREVIEW"
    if has_informative_publisher_type(evidence):
        return "PUBLISHER_TYPE_ONLY"
    return None


def backfill_reason(evidence: ApplicabilityEvidence) -> str:
    if evidence.cache_error:
        return "ERROR_CACHE_READ"
    if has_safe_publisher_rule(evidence):
        return "CLASSIFY_PUBLISHER_RULE"
    if has_classification_preview(evidence):
        return "CLASSIFY_SECTION_TEXT"
    if looks_like_substantive_generic_text(evidence):
        return "CLASSIFY_GENERIC_TEXT"
    if has_informative_publisher_type(evidence):
        return "SKIP_PUBLISHER_TYPE_ONLY"
    if has_only_generic_publisher_type(evidence):
        return "SKIP_GENERIC_PUBLISHER_TYPE"
    if not evidence.cached_result:
        return "SKIP_NO_CACHE"
    if not evidence.classification_text_preview and not evidence.extracted_text_preview:
        return "SKIP_NO_TEXT_EVIDENCE"
    return "SKIP_INSUFFICIENT_TEXT"


def classifier_text(evidence: ApplicabilityEvidence) -> Optional[str]:
    if has_classification_preview(evidence):
        return evidence.classification_text_preview
    if looks_like_substantive_generic_text(evidence):
        return evidence.extracted_text_preview
    return None


def build_evidence(
    record: AssessmentQueueRecord,
    cached_result: Optional[dict[str, Any]],
    cache_error: Optional[str] = None,
) -> ApplicabilityEvidence:
    cached = cached_result or {}
    return ApplicabilityEvidence(
        publisher_type_raw=record.publisher_type_raw or cached.get("publisher_type_raw"),
        publisher_type_normalised=(
            record.publisher_type_normalised
            or cached.get("publisher_type_normalised")
        ),
        classification_text_preview=cached.get("classification_text_preview"),
        extracted_text_preview=cached.get("extracted_text_preview"),
        title=record.title,
        work_type=record.work_type,
        cached_result=bool(cached_result),
        cache_error=cache_error,
    )


def classifier_input(record: AssessmentQueueRecord, evidence: ApplicabilityEvidence) -> dict[str, Any]:
    return {
        "publication_type_raw": record.work_type,
        "publisher_type_normalised": evidence.publisher_type_normalised,
        "title": record.title,
        "abstract": None,
        "methods_text": classifier_text(evidence),
    }


def apply_pilot_review_policy(classification: dict[str, Any]) -> dict[str, Any]:
    result = dict(classification)
    if result.get("applicability_confidence") in {"MEDIUM", "LOW"}:
        result["classification_review_required"] = True
    if result.get("das_applicability") == "UNCLEAR":
        result["classification_review_required"] = True
    validate_classification(result)
    return result


def has_strong_exclusion_evidence(
    evidence: ApplicabilityEvidence,
    classification: dict[str, Any],
) -> bool:
    publisher_type = normalised_publisher_type(evidence)
    if publisher_type in HIGH_SPECIFICITY_NON_RESEARCH_TYPES:
        return True
    # Text-only exclusion is deliberately stricter than EXPECTED. During the
    # pilot, only HIGH-confidence classification from section-prioritised
    # evidence (tier A/B) may remove an output from the denominator. Tier-C
    # generic previews and MEDIUM/LOW text classifications remain unclassified.
    return (
        classification.get("research_subtype")
        in {"CONCEPTUAL_NON_EMPIRICAL", "NON_RESEARCH_OUTPUT"}
        and classification.get("applicability_method") == "TEXT_RULE"
        and classification.get("applicability_confidence") == "HIGH"
        and evidence_tier(evidence) in {"A", "B"}
        and bool(clean_text(classification.get("applicability_evidence")))
    )


def classification_passes_threshold(
    evidence: ApplicabilityEvidence,
    classification: dict[str, Any],
) -> bool:
    applicability = classification.get("das_applicability")
    if applicability == "EXPECTED":
        return True
    if applicability == "UNCLEAR":
        return can_store_unclear(evidence)
    if applicability == "NOT_NORMALLY_EXPECTED":
        return has_strong_exclusion_evidence(evidence, classification)
    return False


def already_classified(record: AssessmentQueueRecord) -> bool:
    return record.research_subtype is not None


def process_record(
    record: AssessmentQueueRecord,
    *,
    row_number: int,
    cached_result: Optional[dict[str, Any]],
    cache_error: Optional[str] = None,
    force: bool = False,
) -> BackfillOutcome:
    common = dict(
        row_number=row_number,
        corpus_id=record.corpus_id,
        openalex_id=record.openalex_id,
        doi=record.doi,
        title=record.title,
    )
    if already_classified(record) and not force:
        return BackfillOutcome(
            **common, action="SKIPPED", reason="ALREADY_CLASSIFIED",
        )

    evidence = build_evidence(record, cached_result, cache_error)
    tier = evidence_tier(evidence)
    source = evidence_source(evidence)
    reason = backfill_reason(evidence)

    if should_leave_unclassified(evidence):
        action = "ERROR" if evidence.cache_error else "UNCLASSIFIED"
        return BackfillOutcome(
            **common,
            action=action,
            reason=reason,
            evidence_tier=tier,
            evidence_source=source,
            cached_result=evidence.cached_result,
            error=evidence.cache_error,
        )

    classification = classify_publication(classifier_input(record, evidence))
    classification = apply_pilot_review_policy(classification)

    if not classification_passes_threshold(evidence, classification):
        return BackfillOutcome(
            **common,
            action="UNCLASSIFIED",
            reason="CLASSIFICATION_FAILED_EVIDENCE_GATE",
            evidence_tier=tier,
            evidence_source=source,
            cached_result=evidence.cached_result,
        )

    validate_classification(classification)
    return BackfillOutcome(
        **common,
        action="CLASSIFIED",
        reason=reason,
        evidence_tier=tier,
        evidence_source=source,
        cached_result=evidence.cached_result,
        classification=classification,
    )


def apply_classification(record: AssessmentQueueRecord, classification: dict[str, Any]) -> None:
    before = record.to_dict()
    for field in APPLICABILITY_FIELDS:
        setattr(record, field, classification[field])
    after = record.to_dict()
    unexpected = [
        (field, before[field], after[field])
        for field in before
        if field not in APPLICABILITY_FIELDS and before[field] != after[field]
    ]
    if unexpected:
        raise RuntimeError(f"Backfill changed protected fields: {unexpected}")


def _atomic_save(queue: list[AssessmentQueueRecord], queue_path: Path) -> None:
    queue_path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(
        prefix=f".{queue_path.stem}_", suffix=".tmp", dir=str(queue_path.parent)
    )
    os.close(fd)
    temporary = Path(name)
    try:
        save_queue(queue, temporary)
        os.replace(temporary, queue_path)
    finally:
        if temporary.exists():
            temporary.unlink()


def timestamped_backup(queue_path: Path) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup = queue_path.with_name(f"{queue_path.stem}.before_applicability_{stamp}{queue_path.suffix}")
    shutil.copy2(queue_path, backup)
    return backup


def load_cached_result(record: AssessmentQueueRecord) -> tuple[Optional[dict[str, Any]], Optional[str]]:
    if not record.doi:
        return None, None
    try:
        doi = normalize_doi(record.doi)
        return load_result(doi), None
    except Exception as exc:
        return None, f"{type(exc).__name__}: {exc}"


def write_report(path: Path, outcomes: Iterable[BackfillOutcome]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=REPORT_FIELDS)
        writer.writeheader()
        for outcome in outcomes:
            writer.writerow(outcome.report_row())


def print_summary(outcomes: list[BackfillOutcome], total_queue: int, changed: int) -> None:
    actions = Counter(o.action for o in outcomes)
    reasons = Counter(o.reason for o in outcomes)
    tiers = Counter(o.evidence_tier for o in outcomes if o.evidence_tier)
    classifications = [o.classification for o in outcomes if o.classification]
    applicability = Counter(c["das_applicability"] for c in classifications)
    confidence = Counter(c["applicability_confidence"] for c in classifications)
    review_required = sum(bool(c["classification_review_required"]) for c in classifications)

    print("\nApplicability backfill summary")
    print("------------------------------")
    print(f"Queue records: {total_queue}")
    print(f"Records examined: {len(outcomes)}")
    print(f"Queue records changed: {changed}")
    for key in ("CLASSIFIED", "UNCLASSIFIED", "SKIPPED", "ERROR"):
        print(f"{key}: {actions[key]}")

    print("\nEvidence tiers")
    for key in sorted(tiers):
        print(f"  {key}: {tiers[key]}")

    print("\nApplicability")
    for key in ("EXPECTED", "NOT_NORMALLY_EXPECTED", "UNCLEAR"):
        print(f"  {key}: {applicability[key]}")

    print("\nConfidence")
    for key in ("HIGH", "MEDIUM", "LOW"):
        print(f"  {key}: {confidence[key]}")
    print(f"  Review required: {review_required}")

    print("\nReasons")
    for key, value in sorted(reasons.items()):
        print(f"  {key}: {value}")


def run_backfill(
    queue_path: Path,
    *,
    limit: Optional[int],
    force: bool,
    cached_only: bool,
    write: bool,
    save_every: int,
    report_path: Optional[Path],
) -> int:
    queue = load_queue(queue_path)
    outcomes: list[BackfillOutcome] = []
    examined = 0
    changed = 0
    changes_since_save = 0
    backup_path: Optional[Path] = None

    for index, record in enumerate(queue):
        cached, cache_error = load_cached_result(record)

        if cached_only and not cached and not cache_error:
            continue
        if already_classified(record) and not force:
            # In cached-only mode, existing classifications are not counted
            # against --limit because no new decision is attempted.
            continue
        if limit is not None and examined >= limit:
            break

        outcome = process_record(
            record,
            row_number=index + 2,
            cached_result=cached,
            cache_error=cache_error,
            force=force,
        )
        outcomes.append(outcome)
        examined += 1

        if outcome.action == "CLASSIFIED" and outcome.classification:
            if write:
                if backup_path is None:
                    backup_path = timestamped_backup(queue_path)
                    print(f"Backup: {backup_path}")
                apply_classification(record, outcome.classification)
                changed += 1
                changes_since_save += 1
                if changes_since_save >= save_every:
                    _atomic_save(queue, queue_path)
                    changes_since_save = 0

    if write and changes_since_save:
        _atomic_save(queue, queue_path)

    if report_path:
        write_report(report_path, outcomes)
        print(f"Report: {report_path}")

    print_summary(outcomes, len(queue), changed)
    return 1 if any(o.action == "ERROR" for o in outcomes) else 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Backfill frozen-v1 DAS applicability from existing cached evidence."
    )
    parser.add_argument("--queue", required=True, type=Path)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--cached-only", action="store_true")
    parser.add_argument(
        "--write", action="store_true",
        help="Persist classifications. Without --write, the script is a dry run.",
    )
    parser.add_argument("--save-every", type=int, default=25)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be at least 1")
    if args.save_every < 1:
        parser.error("--save-every must be at least 1")
    if not args.queue.exists():
        parser.error(f"queue does not exist: {args.queue}")
    return args


def main() -> int:
    args = parse_args()
    mode = "WRITE" if args.write else "DRY RUN"
    print(f"Applicability backfill: {mode}")
    print(f"Queue: {args.queue}")
    return run_backfill(
        args.queue,
        limit=args.limit,
        force=args.force,
        cached_only=args.cached_only,
        write=args.write,
        save_every=args.save_every,
        report_path=args.report,
    )


if __name__ == "__main__":
    raise SystemExit(main())
