from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import pandas as pd

from audit_summary import create_audit_summary_workbook


REDUCED_AUDIT_COLUMNS = [
    "doi",
    "title",
    "publication_year",
    "source_title",
    "publisher",
    "is_oa",
    "oa_status",
    "das_status",
    "assessment_status",
    "retrieval_status",
    "retrieval_source",
    "undetermined_reason",
    "das_heading",
    "das_text",
    "openly_available",
    "available_on_request",
    "not_publicly_available",
    "contained_in_article_or_supplement",
    "contained_in_supplement",
    "code_available",
    "other_access",
    "supplementary_material_available",
    "pre_llm_das_status",
    "llm_used",
    "llm_model",
    "llm_reason",
    "llm_recommended_status",
    "llm_evidence",
    "llm_confidence",
    "llm_error",
    "final_decision_method",
]


@dataclass(frozen=True)
class AuditExportResult:
    full_path: Path
    reduced_path: Path
    summary_path: Path
    row_count: int
    reduced_columns: list[str]
    omitted_columns: list[str]


def safe_filename_part(value: str) -> str:
    value = value.strip()
    value = re.sub(r'[<>:"/\\|?*]+', "_", value)
    value = re.sub(r"\s+", "_", value)
    return value.strip("._") or "unknown"


def validate_export_dataframe(df: pd.DataFrame) -> None:
    if df is None:
        raise ValueError("No assessment data is loaded.")
    if df.empty:
        raise ValueError("The assessment dataset is empty.")
    if len(df.columns) == 0:
        raise ValueError("The assessment dataset has no columns.")

    duplicate_columns = df.columns[df.columns.duplicated()].tolist()
    if duplicate_columns:
        raise ValueError(
            "The assessment dataset contains duplicate column names: "
            + ", ".join(duplicate_columns)
        )


def build_reduced_audit_dataframe(
    df: pd.DataFrame,
) -> tuple[pd.DataFrame, list[str], list[str]]:
    existing_columns = list(df.columns)
    included = [c for c in REDUCED_AUDIT_COLUMNS if c in existing_columns]
    omitted = [c for c in REDUCED_AUDIT_COLUMNS if c not in existing_columns]

    if not included:
        raise ValueError(
            "None of the configured reduced audit columns exist in "
            "the current assessment dataset."
        )

    return df.loc[:, included].copy(), included, omitted


def _short_school_label(school: str) -> str:
    label = school.strip()
    lower = label.lower()
    if lower.startswith("school of "):
        label = label[10:]
    elif lower.startswith("institute for "):
        label = label[14:]
    return safe_filename_part(label)


def _queue_filename(audit_code: str, queue_filename: str | None) -> str:
    """Preserve the working queue filename for cross-machine/Qwen workflows."""
    if queue_filename:
        filename = Path(queue_filename).name
        return filename if filename.lower().endswith(".csv") else f"{filename}.csv"

    code = safe_filename_part(audit_code)
    if code.lower().endswith("_assessment_queue"):
        return f"{code}.csv"
    return f"{code}_assessment_queue.csv"


def finalise_audit_to_teams(
    df: pd.DataFrame,
    teams_root: str | Path,
    faculty: str,
    school: str,
    audit_year: int,
    audit_code: str,
    queue_filename: str | None = None,
) -> AuditExportResult:
    validate_export_dataframe(df)

    if not faculty.strip():
        raise ValueError("Faculty has not been supplied.")
    if not school.strip():
        raise ValueError("School has not been supplied.")
    if not audit_code.strip():
        raise ValueError("Audit code has not been supplied.")

    teams_root = Path(teams_root).expanduser()
    if not teams_root.exists():
        raise FileNotFoundError(
            f"The configured Teams root does not exist: {teams_root}"
        )

    destination = (
        teams_root
        / faculty.strip()
        / school.strip()
        / str(audit_year)
        / "03_Audit_Results"
    )
    destination.mkdir(parents=True, exist_ok=True)

    reduced_df, included_columns, omitted_columns = build_reduced_audit_dataframe(df)

    school_code = _short_school_label(school)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    # The full export intentionally keeps the queue name and replaces the previous
    # Teams copy. This allows another DAS Finder installation (e.g. home/Qwen) to
    # pick it up directly as the same assessment queue.
    full_path = destination / _queue_filename(audit_code, queue_filename)

    # Reporting outputs are timestamped snapshots. Keep names short because the
    # nested SharePoint/OneDrive path can approach Windows path-length limits.
    reduced_path = destination / f"{school_code}_{audit_year}_DAS_reduced_{timestamp}.csv"
    summary_path = destination / f"{school_code}_{audit_year}_DAS_summary_{timestamp}.xlsx"

    if reduced_path.exists() or summary_path.exists():
        raise FileExistsError(
            "An audit reporting export with this timestamp already exists. "
            "Wait one second and try again."
        )

    try:
        # Write directly to final filenames. Temporary-file rename operations proved
        # unreliable on OneDrive/SharePoint-synced folders.
        df.to_csv(
            full_path,
            index=False,
            encoding="utf-8-sig",
            lineterminator="\n",
        )

        reduced_df.to_csv(
            reduced_path,
            index=False,
            encoding="utf-8-sig",
            lineterminator="\n",
        )

        create_audit_summary_workbook(
            reduced_df=reduced_df,
            output_path=summary_path,
            faculty=faculty,
            school=school,
            audit_year=audit_year,
        )

    except Exception:
        # Preserve an existing/full queue copy if the reporting export fails.
        # Timestamped reporting artefacts from this attempt are safe to remove.
        reduced_path.unlink(missing_ok=True)
        summary_path.unlink(missing_ok=True)
        raise

    return AuditExportResult(
        full_path=full_path,
        reduced_path=reduced_path,
        summary_path=summary_path,
        row_count=len(df),
        reduced_columns=included_columns,
        omitted_columns=omitted_columns,
    )
