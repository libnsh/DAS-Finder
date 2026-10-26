"""Reassess Springer-family records in an existing DAS Finder queue.

Examples:
    python -m scripts.backfill_springer_oa data/my_queue.csv --dry-run
    python -m scripts.backfill_springer_oa data/my_queue.csv
    python -m scripts.backfill_springer_oa data/my_queue.csv --limit 5

The script:
- requires SPRINGER_API_KEY;
- selects Springer-family DOIs only;
- skips FULL_STATEMENT_FOUND by default;
- creates a timestamped backup before a live run;
- saves the queue atomically after every record;
- preserves existing Qwen audit fields;
- leaves unrelated queue rows untouched.
"""
from __future__ import annotations

import argparse
import os
import shutil
from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

from assessment.adapter import assess_record
from corpus.assessment_queue import load_queue, save_queue
from pipeline import process_one
from springer_oa import is_springer_family_doi


QWEN_AUDIT_FIELDS = (
    "pre_llm_das_status",
    "pre_llm_das_text",
    "llm_used",
    "llm_model",
    "llm_reason",
    "llm_recommended_status",
    "llm_evidence",
    "llm_confidence",
    "llm_error",
    "final_decision_method",
)


def identity(record) -> str:
    return record.doi or record.openalex_id or record.corpus_id


def is_eligible(record, include_full: bool = False) -> bool:
    if not is_springer_family_doi(record.doi or ""):
        return False
    if not include_full and record.das_status == "FULL_STATEMENT_FOUND":
        return False
    return True


def snapshot_qwen(record) -> dict:
    return {
        field: deepcopy(getattr(record, field, None))
        for field in QWEN_AUDIT_FIELDS
    }


def restore_qwen(record, snapshot: dict) -> None:
    for field, value in snapshot.items():
        if hasattr(record, field):
            setattr(record, field, value)


def atomic_save(queue, queue_path: Path) -> None:
    temporary = queue_path.with_name(f".{queue_path.name}.springer-backfill.tmp")
    try:
        save_queue(queue, temporary)
        temporary.replace(queue_path)
    finally:
        if temporary.exists():
            temporary.unlink()


def timestamped_backup(queue_path: Path) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup = queue_path.with_name(
        f"{queue_path.stem}_before_springer_oa_{stamp}{queue_path.suffix}"
    )
    shutil.copy2(queue_path, backup)
    return backup


def print_plan(queue, indices: list[int]) -> None:
    print(f"Queue rows: {len(queue)}")
    print(f"Eligible Springer-family rows: {len(indices)}")
    print()
    for number, index in enumerate(indices, start=1):
        record = queue[index]
        print(
            f"{number:>4}. row={index + 1:<5} "
            f"doi={identity(record)} | "
            f"das={record.das_status} | "
            f"retrieval={record.retrieval_status} | "
            f"source={record.retrieval_source or '-'}"
        )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Backfill Springer OA JATS retrieval for an existing queue."
    )
    parser.add_argument("queue_csv", type=Path)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="List eligible rows without changing the queue.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Process at most N eligible rows.",
    )
    parser.add_argument(
        "--include-full",
        action="store_true",
        help="Also reassess existing FULL_STATEMENT_FOUND Springer rows.",
    )
    parser.add_argument(
        "--openalex-key",
        default=os.getenv("OPENALEX_API_KEY", ""),
        help="Optional OpenAlex key. Prefer the OPENALEX_API_KEY environment variable.",
    )
    parser.add_argument(
        "--email",
        default="N.Sheppard@leeds.ac.uk",
        help="Email used by retrieval services that require one.",
    )
    args = parser.parse_args()

    if not args.queue_csv.exists():
        raise SystemExit(f"Queue not found: {args.queue_csv}")
    if args.limit is not None and args.limit < 1:
        raise SystemExit("--limit must be at least 1")
    if not os.getenv("SPRINGER_API_KEY", "").strip():
        raise SystemExit(
            "SPRINGER_API_KEY is not configured in this PowerShell session."
        )

    queue = load_queue(args.queue_csv)
    indices = [
        index
        for index, record in enumerate(queue)
        if is_eligible(record, include_full=args.include_full)
    ]
    if args.limit is not None:
        indices = indices[: args.limit]

    print_plan(queue, indices)
    if args.dry_run:
        print("\nDRY RUN: no files were changed.")
        return 0
    if not indices:
        print("\nNo eligible Springer-family rows found. Nothing changed.")
        return 0

    backup = timestamped_backup(args.queue_csv)
    print(f"\nBackup created: {backup}")

    outcomes = Counter()
    for position, index in enumerate(indices, start=1):
        record = queue[index]
        doi = identity(record)
        before_status = record.das_status
        before_source = record.retrieval_source
        qwen_snapshot = snapshot_qwen(record)

        print(f"\n[{position}/{len(indices)}] {doi}")
        print(f"  Before: {before_status} via {before_source or '-'}")

        try:
            assess_record(
                record,
                process_one,
                key=args.openalex_key,
                email=args.email,
                force=True,
            )
            restore_qwen(record, qwen_snapshot)
            atomic_save(queue, args.queue_csv)
            outcomes[record.das_status or "UNKNOWN"] += 1
            print(
                f"  After:  {record.das_status} via "
                f"{record.retrieval_source or '-'}"
            )
            if record.retrieval_source == "springer_oa":
                print("  Springer OA JATS: USED")
            else:
                print("  Springer OA JATS: not the final accepted source")
        except KeyboardInterrupt:
            print("\nInterrupted. Completed records were already saved.")
            return 130
        except Exception as exc:
            # Preserve any completed rows; leave this record's current in-memory
            # state unsaved if its reassessment did not finish safely.
            restore_qwen(record, qwen_snapshot)
            print(f"  ERROR: {type(exc).__name__}: {exc}")

    print("\nSpringer OA backfill complete")
    print(f"Queue updated: {args.queue_csv}")
    print(f"Backup: {backup}")
    print("Outcomes:")
    for status, count in outcomes.most_common():
        print(f"  {status}: {count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
