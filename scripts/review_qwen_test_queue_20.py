"""Resumable 20-record Qwen benchmark for real POSSIBLE_STATEMENT records.

Operates ONLY on:
    data/leeds_2025_assessment_qwen_test_queue_20.csv

Default behavior:
- skips successfully reviewed records;
- reviews unreviewed records;
- retries records with llm_error;
- saves the test queue after every review attempt;
- preserves authoritative das_status, das_text, and undetermined_reason.

Options:
    --force-all      Re-review every record, including prior successes.
    --skip-errors    Do not retry records that currently contain llm_error.
    --limit N        Attempt at most N eligible records this run.
    --timeout N      Qwen request timeout in seconds (default: 300).
"""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
from time import perf_counter

from corpus.assessment_queue import load_queue, save_queue
from llm.review_adapter import apply_qwen_review


QUEUE_PATH = Path("data/leeds_2025_assessment_qwen_test_queue_20.csv")
EXPECTED_ROWS = 20
EXPECTED_STATUS = "POSSIBLE_STATEMENT"


def identity(record) -> str:
    return record.doi or record.openalex_id or record.corpus_id


def validate_test_queue(queue) -> None:
    if len(queue) != EXPECTED_ROWS:
        raise SystemExit(
            f"Safety check failed: expected {EXPECTED_ROWS} rows, "
            f"found {len(queue)}."
        )

    identities = [identity(record).lower() for record in queue]
    if len(set(identities)) != EXPECTED_ROWS:
        raise SystemExit(
            "Safety check failed: queue does not contain 20 unique articles."
        )

    wrong_status = [
        identity(record)
        for record in queue
        if record.das_status != EXPECTED_STATUS
    ]
    if wrong_status:
        raise SystemExit(
            "Safety check failed: every record must retain deterministic "
            f"status {EXPECTED_STATUS}. Problem records: {wrong_status}"
        )

    missing_text = [
        identity(record)
        for record in queue
        if not (record.das_text or "").strip()
    ]
    if missing_text:
        raise SystemExit(
            "Safety check failed: records lack usable das_text: "
            f"{missing_text}"
        )


def is_successfully_reviewed(record) -> bool:
    return bool(
        record.llm_used
        and not record.llm_error
        and record.llm_recommended_status
        and record.llm_confidence
        and record.final_decision_method
        == "deterministic_plus_llm_review"
    )


def should_review(record, *, force_all: bool, retry_errors: bool) -> tuple[bool, str]:
    if force_all:
        return True, "forced"
    if is_successfully_reviewed(record):
        return False, "successful_review_exists"
    if record.llm_error:
        if retry_errors:
            return True, "retry_error"
        return False, "error_retry_disabled"
    return True, "unreviewed"


def assert_authoritative_fields_preserved(
    record,
    *,
    original_status,
    original_text,
    original_undetermined_reason,
) -> None:
    if record.das_status != original_status:
        raise RuntimeError("SAFETY FAILURE: Qwen changed das_status.")
    if record.das_text != original_text:
        raise RuntimeError("SAFETY FAILURE: Qwen changed das_text.")
    if record.undetermined_reason != original_undetermined_reason:
        raise RuntimeError("SAFETY FAILURE: Qwen changed undetermined_reason.")
    if record.pre_llm_das_status != original_status:
        raise RuntimeError(
            "SAFETY FAILURE: pre_llm_das_status does not preserve Python status."
        )
    if record.pre_llm_das_text != original_text:
        raise RuntimeError(
            "SAFETY FAILURE: pre_llm_das_text does not preserve Python evidence."
        )


def print_summary(queue, attempted_this_run: int, skipped_this_run: int) -> None:
    recommendations = Counter(
        record.llm_recommended_status or "NO_RECOMMENDATION"
        for record in queue
        if record.llm_used
    )
    errors = sum(bool(record.llm_error) for record in queue)
    successes = sum(is_successfully_reviewed(record) for record in queue)
    unreviewed = sum(not record.llm_used for record in queue)

    print()
    print("=" * 78)
    print("BENCHMARK SUMMARY")
    print("=" * 78)
    print(f"Attempted this run:       {attempted_this_run}")
    print(f"Skipped this run:         {skipped_this_run}")
    print(f"Successful reviews total: {successes}")
    print(f"Review errors total:      {errors}")
    print(f"Unreviewed total:         {unreviewed}")
    print()
    print("Qwen recommendations:")
    for status in (
        "FULL_STATEMENT_FOUND",
        "POSSIBLE_STATEMENT",
        "NO_STATEMENT_FOUND",
        "UNDETERMINED",
        "NO_RECOMMENDATION",
    ):
        print(f"  {status:<24} {recommendations.get(status, 0)}")

    print()
    print("Python/Qwen comparisons:")
    for record in queue:
        if not record.llm_used:
            outcome = "UNREVIEWED"
        elif record.llm_error:
            outcome = "REVIEW ERROR"
        elif record.llm_recommended_status == record.das_status:
            outcome = "AGREE"
        else:
            outcome = "DISAGREE"

        print(
            f"  {identity(record)} | Python={record.das_status} | "
            f"Qwen={record.llm_recommended_status or '-'} | "
            f"Confidence={record.llm_confidence or '-'} | {outcome}"
        )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--force-all",
        action="store_true",
        help="Re-review every record, including prior successful reviews.",
    )
    parser.add_argument(
        "--skip-errors",
        action="store_true",
        help="Do not retry rows that currently contain llm_error.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Maximum eligible records to attempt this run.",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=300,
        help="Qwen request timeout in seconds (default: 300).",
    )
    args = parser.parse_args()

    if args.limit is not None and args.limit < 1:
        raise SystemExit("--limit must be at least 1.")
    if args.timeout < 1:
        raise SystemExit("--timeout must be at least 1 second.")
    if not QUEUE_PATH.exists():
        raise SystemExit(f"Test queue not found: {QUEUE_PATH}")

    queue = load_queue(QUEUE_PATH)
    validate_test_queue(queue)

    review_plan = []
    skipped_reasons = Counter()
    for index, record in enumerate(queue):
        review, reason = should_review(
            record,
            force_all=args.force_all,
            retry_errors=not args.skip_errors,
        )
        if review:
            review_plan.append((index, reason))
        else:
            skipped_reasons[reason] += 1

    if args.limit is not None:
        review_plan = review_plan[: args.limit]

    print()
    print("=" * 78)
    print("RESUMABLE 20-RECORD QWEN BENCHMARK")
    print("=" * 78)
    print(f"Queue: {QUEUE_PATH}")
    print(f"Records in queue: {len(queue)}")
    print(f"Eligible this run: {len(review_plan)}")
    print(f"Timeout: {args.timeout} seconds")
    print("Each attempted review is saved immediately.")
    print("Authoritative deterministic fields will not be changed.")
    if skipped_reasons:
        print(f"Skipped before run: {dict(skipped_reasons)}")

    attempted = 0
    for plan_position, (index, route_reason) in enumerate(review_plan, start=1):
        record = queue[index]
        record_identity = identity(record)
        original_status = record.das_status
        original_text = record.das_text
        original_undetermined_reason = record.undetermined_reason

        print()
        print("-" * 78)
        print(
            f"{plan_position}/{len(review_plan)} | queue row {index + 1}/{len(queue)} | "
            f"{record_identity}"
        )
        print(f"Route: {route_reason}")
        print("Sending to Qwen...")

        started = perf_counter()
        apply_qwen_review(
            record,
            timeout=args.timeout,
            force=True,
        )
        elapsed = perf_counter() - started

        assert_authoritative_fields_preserved(
            record,
            original_status=original_status,
            original_text=original_text,
            original_undetermined_reason=original_undetermined_reason,
        )

        # Persist immediately after this attempt, including a controlled error.
        save_queue(queue, QUEUE_PATH)
        attempted += 1

        print(f"Review attempt complete in {elapsed:.1f} s; queue saved.")
        print(f"Python status:       {record.das_status}")
        print(f"Qwen recommendation: {record.llm_recommended_status or '-'}")
        print(f"Qwen confidence:     {record.llm_confidence or '-'}")
        if record.llm_error:
            print(f"Qwen error:          {record.llm_error}")
        if record.llm_evidence:
            print(f"Qwen evidence:       {record.llm_evidence}")

    print_summary(
        queue,
        attempted_this_run=attempted,
        skipped_this_run=len(queue) - attempted,
    )

    print()
    print(f"Saved: {QUEUE_PATH}")
    print("All authoritative das_status, das_text, and undetermined_reason values were preserved.")


if __name__ == "__main__":
    main()
