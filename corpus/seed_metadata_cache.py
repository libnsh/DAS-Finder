"""Seed DAS Finder v5's OpenAlex metadata cache from the frozen raw corpus.

Run from the DAS Finder v5 project root. This makes no network requests.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from cache_store import metadata_path, write_json
from openalex_client import normalize_doi


def load_raw_corpus(path: str | Path) -> list[dict]:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Raw OpenAlex corpus not found: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("Expected the raw OpenAlex corpus JSON to contain a list of works.")
    return data


def seed_metadata_cache(
    raw_json: str | Path,
    *,
    overwrite: bool = False,
) -> dict:
    works = load_raw_corpus(raw_json)

    stats = {
        "raw_records": len(works),
        "with_doi": 0,
        "without_doi": 0,
        "seeded": 0,
        "already_cached": 0,
        "overwritten": 0,
        "duplicate_dois": 0,
        "invalid_dois": 0,
    }

    seen_dois: set[str] = set()

    for work in works:
        doi = normalize_doi(work.get("doi"))

        if not work.get("doi"):
            stats["without_doi"] += 1
            continue

        if not doi:
            stats["invalid_dois"] += 1
            continue

        stats["with_doi"] += 1

        if doi in seen_dois:
            stats["duplicate_dois"] += 1
            continue
        seen_dois.add(doi)

        target = metadata_path(doi)

        if target.exists() and not overwrite:
            stats["already_cached"] += 1
            continue

        existed = target.exists()
        write_json(target, work)

        if existed:
            stats["overwritten"] += 1
        else:
            stats["seeded"] += 1

    stats["unique_valid_dois"] = len(seen_dois)
    stats["cache_records_available"] = (
        stats["seeded"] + stats["already_cached"] + stats["overwritten"]
    )
    return stats


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Seed cache_v5 OpenAlex metadata from a frozen raw corpus JSON."
    )
    parser.add_argument(
        "raw_json",
        nargs="?",
        default="data/leeds_2025_openalex.json",
        help="Path to the frozen raw OpenAlex corpus JSON.",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace metadata cache entries that already exist.",
    )
    args = parser.parse_args()

    stats = seed_metadata_cache(args.raw_json, overwrite=args.overwrite)

    print("OpenAlex metadata cache seed complete")
    for key, value in stats.items():
        print(f"{key}: {value}")


if __name__ == "__main__":
    main()
