"""Review five real POSSIBLE_STATEMENT records with Qwen.

Operates ONLY on the five-record experimental queue. The queue is persisted
after every attempted Qwen review so completed audit work survives interruption.
Authoritative deterministic das_status and das_text are never changed.
"""
from __future__ import annotations

from pathlib import Path
from time import perf_counter

from corpus.assessment_queue import load_queue, save_queue
from llm.review_adapter import apply_qwen_review


QUEUE_PATH = Path("data/leeds_2025_assessment_qwen_test_queue_5.csv")
EXPECTED_ROWS = 5
EXPECTED_STATUS = "POSSIBLE_STATEMENT"


def validate_test_queue(queue):
    if len(queue) != EXPECTED_ROWS:
        raise SystemExit(
            f"Safety check failed: expected {EXPECTED_ROWS} rows, found {len(queue)}."
        )

    identities = [record.openalex_id or record.doi for record in queue]
    if len(set(identities)) != EXPECTED_ROWS:
        raise SystemExit(
            "Safety check failed: test queue does not contain five unique articles."
        )

    wrong_status = [
        record.doi or record.openalex_id
        for record in queue
        if record.das_status != EXPECTED_STATUS
    ]
    if wrong_status:
        raise SystemExit(
            "Safety check failed: every test record must begin as "
            f"{EXPECTED_STATUS}. Problem records: {wrong_status}"
        )

    missing_text = [
        record.doi or record.openalex_id
        for record in queue
        if not (record.das_text or "").strip()
    ]
    if missing_text:
        raise SystemExit(
            "Safety check failed: these records have no usable das_text: "
            f"{missing_text}"
        )


def main():
    if not QUEUE_PATH.exists():
        raise SystemExit(f"Test queue not found: {QUEUE_PATH}")

    queue = load_queue(QUEUE_PATH)
    validate_test_queue(queue)

    print()
    print("=" * 72)
    print("REAL QWEN TEST QUEUE")
    print("=" * 72)
    print(f"Input: {QUEUE_PATH}")
    print(f"Records: {len(queue)}")
    print("Authoritative Python status will NOT be changed.")
    print("Each review attempt is saved immediately.")
    print()

    results = []

    for number, record in enumerate(queue, start=1):
        identity = record.doi or record.openalex_id
        original_status = record.das_status
        original_text = record.das_text

        print("-" * 72)
        print(f"{number}/{len(queue)} {identity}")
        print("-" * 72)
        print("Sending to Qwen...")

        started = perf_counter()
        apply_qwen_review(record, force=True)
        elapsed = perf_counter() - started

        # Hard safety assertions before persistence.
        if record.das_status != original_status:
            raise RuntimeError("SAFETY FAILURE: Qwen review changed das_status.")
        if record.das_text != original_text:
            raise RuntimeError("SAFETY FAILURE: Qwen review changed das_text.")
        if record.pre_llm_das_status != original_status:
            raise RuntimeError(
                "SAFETY FAILURE: pre_llm_das_status does not preserve the Python result."
            )
        if record.pre_llm_das_text != original_text:
            raise RuntimeError(
                "SAFETY FAILURE: pre_llm_das_text does not preserve the Python evidence."
            )

        # Persist immediately after this review attempt succeeds or fails.
        save_queue(queue, QUEUE_PATH)

        print(f"Review attempt complete in {elapsed:.1f} s; queue saved.")
        print(f"Python status:       {original_status}")
        print(f"Qwen recommendation: {record.llm_recommended_status or '-'}")
        print(f"Qwen confidence:     {record.llm_confidence or '-'}")
        if record.llm_error:
            print(f"Qwen error:          {record.llm_error}")
        if record.llm_evidence:
            print("Qwen evidence:")
            print(record.llm_evidence)

        results.append(
            (
                identity,
                original_status,
                record.llm_recommended_status,
                record.llm_confidence,
                record.llm_error,
                elapsed,
            )
        )

    print()
    print("=" * 72)
    print("COMPARISON")
    print("=" * 72)

    for identity, python_status, qwen_status, confidence, error, elapsed in results:
        if error:
            comparison = "REVIEW ERROR"
        elif qwen_status == python_status:
            comparison = "AGREE"
        else:
            comparison = "DISAGREE"

        print()
        print(identity)
        print(f"  Python:     {python_status}")
        print(f"  Qwen:       {qwen_status or '-'}")
        print(f"  Confidence: {confidence or '-'}")
        print(f"  Time:       {elapsed:.1f} s")
        print(f"  Comparison: {comparison}")

    print()
    print("=" * 72)
    print("TEST COMPLETE")
    print("=" * 72)
    print(f"Saved: {QUEUE_PATH}")
    print("All authoritative das_status and das_text values were preserved.")


if __name__ == "__main__":
    main()
