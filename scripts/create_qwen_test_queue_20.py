"""Create a 20-record real POSSIBLE_STATEMENT queue for Qwen benchmarking.

Source (never modified):
    data/leeds_2025_assessment_queue.csv

Output (overwritten only with --force):
    data/leeds_2025_assessment_qwen_test_queue_20.csv

Selection is deterministic and reproducible: the first 20 unique eligible
records in source-queue order. Eligible records must be POSSIBLE_STATEMENT
with non-empty das_text.
"""
from __future__ import annotations

import argparse
from pathlib import Path

from corpus.assessment_queue import load_queue, save_queue

SOURCE = Path("data/leeds_2025_assessment_queue.csv")
OUTPUT = Path("data/leeds_2025_assessment_qwen_test_queue_20.csv")
TARGET = 20


def identity(record) -> str:
    return (record.doi or record.openalex_id or record.corpus_id).strip()


def clear_qwen_audit(record) -> None:
    """Make the benchmark a fresh Qwen review while preserving Python result."""
    record.pre_llm_das_status = None
    record.pre_llm_das_text = None
    record.llm_used = False
    record.llm_model = None
    record.llm_reason = None
    record.llm_recommended_status = None
    record.llm_evidence = None
    record.llm_confidence = None
    record.llm_error = None
    record.final_decision_method = "deterministic"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--force",
        action="store_true",
        help="Replace an existing 20-record test queue.",
    )
    args = parser.parse_args()

    if not SOURCE.exists():
        raise SystemExit(f"Master queue not found: {SOURCE}")

    if OUTPUT.exists() and not args.force:
        raise SystemExit(
            f"Output already exists: {OUTPUT}\n"
            "Refusing to overwrite it. Use --force only if intentional."
        )

    queue = load_queue(SOURCE)
    chosen = []
    seen = set()

    for record in queue:
        if record.das_status != "POSSIBLE_STATEMENT":
            continue
        if not (record.das_text or "").strip():
            continue

        key = identity(record).lower()
        if not key or key in seen:
            continue

        seen.add(key)
        clear_qwen_audit(record)
        chosen.append(record)

        if len(chosen) == TARGET:
            break

    if len(chosen) != TARGET:
        raise SystemExit(
            f"Found only {len(chosen)} unique eligible POSSIBLE_STATEMENT "
            f"records; {TARGET} are required."
        )

    # Hard safety checks before write.
    assert len(chosen) == TARGET
    assert len({identity(r).lower() for r in chosen}) == TARGET
    assert all(r.das_status == "POSSIBLE_STATEMENT" for r in chosen)
    assert all((r.das_text or "").strip() for r in chosen)
    assert all(not r.llm_used for r in chosen)

    save_queue(chosen, OUTPUT)

    print(f"Created: {OUTPUT}")
    print(f"Source queue unchanged: {SOURCE}")
    print(f"Records: {len(chosen)}")
    print("All records: POSSIBLE_STATEMENT with non-empty das_text")
    print("All records: unique by DOI/OpenAlex identity")
    print("Qwen audit fields reset for a fresh benchmark")
    print()
    print("Selected records:")
    for number, record in enumerate(chosen, start=1):
        print(f"{number:>2}. {identity(record)} | {record.title or ''}")


if __name__ == "__main__":
    main()
