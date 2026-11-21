from __future__ import annotations

import os
import re
import tempfile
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
    "llm_recommended_status",
    "llm_confidence",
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


def write_csv_to_temp(df: pd.DataFrame, destination_directory: Path) -> Path:
    file_descriptor, temporary_name = tempfile.mkstemp(
        prefix=".das_finder_export_",
        suffix=".tmp",
        dir=destination_directory,
    )
    os.close(file_descriptor)
    temporary_path = Path(temporary_name)

    try:
        df.to_csv(
            temporary_path,
            index=False,
            encoding="utf-8-sig",
            lineterminator="\n",
        )
        return temporary_path
    except Exception:
        temporary_path.unlink(missing_ok=True)
        raise


def finalise_audit_to_teams(
    df: pd.DataFrame,
    teams_root: str | Path,
    faculty: str,
    school: str,
    audit_year: int,
    audit_code: str,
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
    timestamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    code = safe_filename_part(audit_code)
    school_code = safe_filename_part(school)

    full_path = destination / f"{code}_{school_code}_DAS_audit_full_{timestamp}.csv"
    reduced_path = destination / f"{code}_{school_code}_DAS_audit_reduced_{timestamp}.csv"
    summary_path = destination / f"{code}_{school_code}_DAS_summary_{timestamp}.xlsx"

    if full_path.exists() or reduced_path.exists() or summary_path.exists():
        raise FileExistsError(
            "An audit export with this timestamp already exists. "
            "Wait one second and try again."
        )

    full_temp = None
    reduced_temp = None

    try:
        full_temp = write_csv_to_temp(df, destination)
        reduced_temp = write_csv_to_temp(reduced_df, destination)

        full_temp.replace(full_path)
        full_temp = None

        reduced_temp.replace(reduced_path)
        reduced_temp = None

        create_audit_summary_workbook(
            reduced_df=reduced_df,
            output_path=summary_path,
            faculty=faculty,
            school=school,
            audit_year=audit_year,
        )
    except Exception:
        if full_temp is not None:
            full_temp.unlink(missing_ok=True)
        if reduced_temp is not None:
            reduced_temp.unlink(missing_ok=True)

        full_path.unlink(missing_ok=True)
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
