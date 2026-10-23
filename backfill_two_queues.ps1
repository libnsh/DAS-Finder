param(
    [Parameter(Mandatory=$true)]
    [string]$EarthEnvironmentCsv,

    [Parameter(Mandatory=$true)]
    [string]$GeographyCsv,

    [switch]$Apply
)

$ErrorActionPreference = 'Stop'

$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$PythonExe = Join-Path $ProjectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path $PythonExe)) { $PythonExe = 'python' }

$Mode = if ($Apply) { '--apply' } else { '--dry-run' }

$py = @'
import argparse
import csv
import shutil
import sys
from dataclasses import dataclass, asdict
from pathlib import Path

PROJECT_ROOT = Path.cwd()
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from statement_classifier import classify
from dataset_links import extract_das_links, compare_dataset_links, normalize_dataset_identifier

SUBTYPE_FIELDS = [
    "openly_available",
    "code_available",
    "controlled_access",
    "available_on_request",
    "contained_in_article",
    "contained_in_supplement",
    "no_new_data",
    "not_publicly_available",
    "other_access",
]

DERIVED_FIELDS = SUBTYPE_FIELDS + [
    "classification_evidence",
    "das_extracted_links",
    "das_dataset_dois",
    "dataset_link_match",
]

PROTECTED_FIELDS = [
    "record_id", "doi", "title", "journal", "publisher",
    "das_status", "das_heading", "das_text",
    "assessment_status", "retrieval_status", "retrieval_source",
    "retrieval_url", "assessment_attempts", "assessment_timestamp",
    "symplectic_associated_dataset_link",
]

EXPECTED = {
    "earth": {
        "10.1002/qj.4923": {
            "available_on_request": "TRUE",
            "other_access": "FALSE",
        },
        "10.1016/j.ocecoaman.2025.107543": {
            "available_on_request": "TRUE",
            "other_access": "FALSE",
        },
    },
    "geography": {
        "10.1111/gcb.70069": {
            "das_dataset_dois_contains": "10.5061/dryad.tb2rbp0ch",
            "dataset_link_match": "EXACT_IDENTIFIER_MATCH",
        }
    },
}

@dataclass
class Change:
    queue: str
    record_id: str
    doi: str
    field: str
    old_value: str
    new_value: str


def clean(value):
    if value is None:
        return ""
    return str(value).strip()


def is_true(value):
    return clean(value).lower() in {"true", "1", "yes", "y"}


def bool_csv(value):
    return "TRUE" if bool(value) else "FALSE"


def serialise(values):
    out = []
    for value in values:
        value = clean(value)
        if value and value not in out:
            out.append(value)
    return " | ".join(out)


def dataset_dois_from_links(links, article_doi=""):
    """Return conservative dataset DOI candidates, excluding the article DOI.

    Also reject obvious PDF-concatenation artefacts where an extracted DOI
    starts with the article DOI and then continues with appended text.
    """
    out = []
    article = clean(article_doi).lower()
    article = article.removeprefix("https://doi.org/").removeprefix("http://doi.org/").removeprefix("doi:")
    article = article.split("#", 1)[0].split("?", 1)[0].rstrip(".,;:)]}")

    for link in links:
        canonical = clean(normalize_dataset_identifier(link)).lower()
        if not canonical.startswith("10."):
            continue

        # Never classify the publication's own DOI as a dataset DOI.
        if article and canonical == article:
            continue

        # Reject a DOI token made by PDF text concatenation onto the article DOI,
        # e.g. 10.3390/en19010142Energies2026. Genuine distinct dataset DOIs
        # remain eligible because they do not begin with the full article DOI.
        if article and canonical.startswith(article) and len(canonical) > len(article):
            continue

        if canonical not in out:
            out.append(canonical)
    return out


def read_csv(path):
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise RuntimeError(f"No CSV header: {path}")
        return list(reader), list(reader.fieldnames)


def write_csv(path, rows, fields):
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def protected_snapshot(rows):
    return [
        {name: clean(row.get(name)) for name in PROTECTED_FIELDS if name in row}
        for row in rows
    ]


def assert_protected(before, after):
    if len(before) != len(after):
        raise RuntimeError("Row count changed during metadata backfill")
    for idx, (old, row) in enumerate(zip(before, after), start=1):
        for field, old_value in old.items():
            if clean(row.get(field)) != old_value:
                raise RuntimeError(f"Protected field changed at row {idx}: {field}")


def set_value(queue, row, field, new_value, changes):
    if field in PROTECTED_FIELDS:
        raise RuntimeError(f"Refusing to alter protected field: {field}")
    old = clean(row.get(field))
    new = clean(new_value)

    # Boolean fields are compared semantically so True/TRUE and False/FALSE
    # do not create audit noise. A blank existing Boolean is also treated as
    # false for comparison only; it is left blank unless classification truly
    # changes the semantic value to true.
    if field in SUBTYPE_FIELDS:
        old_bool = is_true(old)
        new_bool = is_true(new)
        if old_bool == new_bool:
            return False

    if old == new:
        return False
    changes.append(Change(queue, clean(row.get("record_id")), clean(row.get("doi")), field, old, new))
    row[field] = new
    return True


def find_acceptable_symplectic_field(fields):
    for candidate in (
        "symplectic_associated_dataset_link",
        "Associated dataset [link]",
        "associated_dataset_link",
    ):
        if candidate in fields:
            return candidate
    return None


def process(queue, path, apply):
    rows, fields = read_csv(path)
    if "doi" not in fields or "das_status" not in fields or "das_text" not in fields:
        raise RuntimeError(f"{path}: required doi/das_status/das_text column missing")

    sym_field = find_acceptable_symplectic_field(fields)
    for field in DERIVED_FIELDS:
        if field not in fields:
            fields.append(field)

    before = protected_snapshot(rows)
    changes = []
    eligible = 0
    changed_rows = 0

    for row in rows:
        if clean(row.get("das_status")) != "FULL_STATEMENT_FOUND":
            continue
        text = clean(row.get("das_text"))
        if not text:
            continue
        eligible += 1
        row_changed = False

        result = classify(text)
        for field in SUBTYPE_FIELDS:
            row_changed |= set_value(queue, row, field, bool_csv(result.get(field, False)), changes)
        row_changed |= set_value(queue, row, "classification_evidence", clean(result.get("classification_evidence")), changes)

        links = [clean(v) for v in extract_das_links(text) if clean(v)]
        dois = dataset_dois_from_links(links, row.get("doi"))
        row_changed |= set_value(queue, row, "das_extracted_links", serialise(links), changes)
        row_changed |= set_value(queue, row, "das_dataset_dois", serialise(dois), changes)

        if sym_field:
            # Cross-reference against the conservative canonical dataset DOI
            # set, not the broad raw-link evidence. This prevents malformed
            # PDF-concatenation links and publication DOI artefacts from
            # influencing dataset_link_match.
            comparison_links = [f"https://doi.org/{doi}" for doi in dois]
            match = compare_dataset_links(
                clean(row.get(sym_field)),
                comparison_links,
            )
            row_changed |= set_value(queue, row, "dataset_link_match", match, changes)

        if row_changed:
            changed_rows += 1

    assert_protected(before, rows)

    print(f"\n[{queue}] {path}")
    print(f"Rows: {len(rows)}")
    print(f"Eligible FULL_STATEMENT_FOUND rows: {eligible}")
    print(f"Rows with proposed metadata changes: {changed_rows}")
    print(f"Field changes: {len(changes)}")
    if not sym_field:
        print("WARNING: no Symplectic dataset-link column found; dataset_link_match not recalculated")

    for change in changes:
        print(f"{change.doi or change.record_id}: {change.field}: {change.old_value!r} -> {change.new_value!r}")

    expected = EXPECTED[queue]
    by_doi = {clean(row.get("doi")).lower(): row for row in rows}
    failures = []
    for doi, checks in expected.items():
        row = by_doi.get(doi.lower())
        if row is None:
            failures.append(f"Known regression DOI not found: {doi}")
            continue
        for field, wanted in checks.items():
            if field == "das_dataset_dois_contains":
                actual = clean(row.get("das_dataset_dois"))
                if wanted.lower() not in actual.lower():
                    failures.append(f"{doi}: das_dataset_dois does not contain {wanted!r}; got {actual!r}")
            else:
                actual = clean(row.get(field))
                if actual.upper() != wanted.upper():
                    failures.append(f"{doi}: {field} expected {wanted!r}; got {actual!r}")

    if failures:
        raise RuntimeError("Acceptance check failed:\n  " + "\n  ".join(failures))

    print("Known-regression acceptance checks: PASS")

    log_path = path.with_name(path.stem + ".metadata_backfill_changes.csv")
    if changes:
        with log_path.open("w", encoding="utf-8-sig", newline="") as handle:
            names = list(asdict(changes[0]).keys())
            writer = csv.DictWriter(handle, fieldnames=names)
            writer.writeheader()
            writer.writerows(asdict(c) for c in changes)
        print(f"Change log: {log_path}")

    if not apply:
        print("DRY RUN ONLY - queue unchanged")
        return

    if not changes:
        print("No changes to apply")
        return

    backup = path.with_name(path.stem + ".pre_metadata_backfill" + path.suffix)
    if backup.exists():
        raise RuntimeError(f"Backup already exists; refusing to overwrite: {backup}")
    shutil.copy2(path, backup)

    temp = path.with_name(path.name + ".tmp")
    write_csv(temp, rows, fields)
    check_rows, _ = read_csv(temp)
    assert_protected(before, check_rows)
    if len(check_rows) != len(rows):
        raise RuntimeError("Written CSV row count differs from source")
    temp.replace(path)
    print(f"Backup: {backup}")
    print(f"UPDATED: {path}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--earth", required=True)
    parser.add_argument("--geography", required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    process("earth", Path(args.earth).resolve(), args.apply)
    process("geography", Path(args.geography).resolve(), args.apply)
    print("\nBACKFILL COMPLETE" if args.apply else "\nDRY RUN COMPLETE")

if __name__ == "__main__":
    main()
'@

$tempPy = Join-Path ([System.IO.Path]::GetTempPath()) 'das_metadata_backfill_two_queues.py'
Set-Content -Path $tempPy -Value $py -Encoding UTF8

try {
    $pythonArgs = @(
        $tempPy,
        '--earth', (Resolve-Path $EarthEnvironmentCsv).Path,
        '--geography', (Resolve-Path $GeographyCsv).Path
    )
    if ($Apply) { $pythonArgs += '--apply' }

    Write-Host "DAS Finder metadata-only backfill" -ForegroundColor Cyan
    Write-Host "Mode: $(if ($Apply) { 'APPLY' } else { 'DRY RUN' })" -ForegroundColor Yellow
    & $PythonExe @pythonArgs
    if ($LASTEXITCODE -ne 0) {
        throw "Backfill failed with Python exit code $LASTEXITCODE"
    }
}
finally {
    Remove-Item $tempPy -Force -ErrorAction SilentlyContinue
}
