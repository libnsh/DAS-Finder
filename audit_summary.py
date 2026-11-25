from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo


STATUS_ORDER = [
    "FULL_STATEMENT_FOUND",
    "POSSIBLE_STATEMENT",
    "NO_STATEMENT_FOUND",
    "UNDETERMINED",
]

STATUS_LABELS = {
    "FULL_STATEMENT_FOUND": "Full statement found",
    "POSSIBLE_STATEMENT": "Possible statement",
    "NO_STATEMENT_FOUND": "No statement found",
    "UNDETERMINED": "Undetermined",
}

STATUS_COLOURS = {
    "FULL_STATEMENT_FOUND": "70AD47",
    "POSSIBLE_STATEMENT": "FFC000",
    "NO_STATEMENT_FOUND": "5B9BD5",
    "UNDETERMINED": "A5A5A5",
}

ACCESS_FIELDS = [
    ("openly_available", "Openly available"),
    ("available_on_request", "Available on request"),
    ("contained_in_article_or_supplement", "Contained in article/supplement"),
    ("contained_in_supplement", "Contained in supplement"),
    ("not_publicly_available", "Not publicly available"),
    ("code_available", "Code available"),
    ("other_access", "Other access"),
]

TRUE_VALUES = {"true", "1", "yes", "y", "t"}


@dataclass(frozen=True)
class AuditSummaryResult:
    workbook_path: Path
    row_count: int
    full_statement_count: int
    possible_statement_count: int
    no_statement_count: int
    undetermined_count: int
    openly_available_count: int


def _resolve_status_column(df: pd.DataFrame) -> str:
    """Return the final DAS classification column.

    assessment_status is deliberately not accepted here: values such as ASSESSED
    describe pipeline completion, not the DAS outcome.
    """
    if "das_status" not in df.columns:
        raise ValueError(
            "The reduced audit dataset must contain 'das_status' for DAS summary metrics."
        )

    observed = set(_normalise_status(df["das_status"]).dropna().unique())
    recognised = set(STATUS_ORDER)
    if not (observed & recognised):
        raise ValueError(
            "The 'das_status' column contains no recognised DAS outcomes: "
            + ", ".join(sorted(observed))
        )
    return "das_status"


def _normalise_status(series: pd.Series) -> pd.Series:
    return series.fillna("").astype(str).str.strip().str.upper()


def _as_boolean(series: pd.Series) -> pd.Series:
    if pd.api.types.is_bool_dtype(series):
        return series.fillna(False)
    return (
        series.fillna("")
        .astype(str)
        .str.strip()
        .str.lower()
        .isin(TRUE_VALUES)
    )


def _safe_text_series(df: pd.DataFrame, column: str, fallback: str) -> pd.Series:
    if column not in df.columns:
        return pd.Series([fallback] * len(df), index=df.index, dtype="object")
    result = df[column].fillna("").astype(str).str.strip()
    return result.mask(result.eq(""), fallback)


def _percentage(count: int, denominator: int) -> float:
    return count / denominator if denominator else 0.0


def _write_dataframe(ws, df: pd.DataFrame, start_row: int = 1, start_col: int = 1) -> None:
    for col_offset, column in enumerate(df.columns, start=start_col):
        cell = ws.cell(row=start_row, column=col_offset, value=str(column))
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="4472C4")
        cell.alignment = Alignment(horizontal="center")

    for row_offset, row in enumerate(df.itertuples(index=False, name=None), start=start_row + 1):
        for col_offset, value in enumerate(row, start=start_col):
            ws.cell(row=row_offset, column=col_offset, value=value)


def _add_excel_table(ws, name: str, min_row: int, min_col: int, max_row: int, max_col: int) -> None:
    if max_row <= min_row:
        return
    ref = f"{get_column_letter(min_col)}{min_row}:{get_column_letter(max_col)}{max_row}"
    table = Table(displayName=name, ref=ref)
    table.tableStyleInfo = TableStyleInfo(
        name="TableStyleMedium2",
        showFirstColumn=False,
        showLastColumn=False,
        showRowStripes=True,
        showColumnStripes=False,
    )
    ws.add_table(table)


def _autofit(ws, max_width: int = 45) -> None:
    for column_cells in ws.columns:
        length = 0
        column_letter = get_column_letter(column_cells[0].column)
        for cell in column_cells:
            if cell.value is not None:
                length = max(length, len(str(cell.value)))
        ws.column_dimensions[column_letter].width = min(max(length + 2, 10), max_width)


def _add_horizontal_bar_chart(
    ws,
    *,
    title: str,
    data_min_row: int,
    data_max_row: int,
    category_col: int,
    data_cols: Iterable[int],
    anchor: str,
    percent_axis: bool = False,
    height: float = 7.5,
    width: float = 13.5,
    show_legend: bool = True,
) -> None:
    """Add a simple Excel-compatible horizontal bar chart.

    Keep chart features conservative because complex openpyxl chart combinations can
    trigger Excel's workbook repair dialog, especially after SharePoint/Protected View.
    """
    data_cols = list(data_cols)
    chart = BarChart()
    chart.type = "bar"
    chart.style = 10
    chart.title = title
    chart.height = height
    chart.width = width
    chart.y_axis.title = ""
    chart.x_axis.title = "Percentage" if percent_axis else "Publications"
    chart.legend = None if not show_legend else chart.legend

    if percent_axis:
        chart.grouping = "clustered"
        chart.x_axis.scaling.min = 0
        chart.x_axis.scaling.max = 1
        chart.x_axis.numFmt = "0%"

    categories = Reference(
        ws, min_col=category_col, min_row=data_min_row + 1, max_row=data_max_row
    )
    for data_col in data_cols:
        values = Reference(
            ws, min_col=data_col, min_row=data_min_row, max_row=data_max_row
        )
        chart.add_data(values, titles_from_data=True)

    chart.set_categories(categories)


    # Keep the numeric axis explicitly left-to-right.
    chart.x_axis.scaling.orientation = "minMax"
    chart.x_axis.scaling.min = 0

    # Single-series charts use one meaningful colour rather than arbitrary per-bar colours.
    chart.varyColors = False
    if len(data_cols) == 1 and chart.series:
        series = chart.series[0]
        series.graphicalProperties.solidFill = "4472C4"
        series.graphicalProperties.line.solidFill = "4472C4"

    ws.add_chart(chart, anchor)

def _chart_order(df: pd.DataFrame) -> pd.DataFrame:
    """Reverse source rows because Excel bar charts draw the first row at the bottom."""
    return df.iloc[::-1].reset_index(drop=True)

def _build_status_summary(df: pd.DataFrame, status_col: str) -> pd.DataFrame:
    status = _normalise_status(df[status_col])
    total = len(df)
    rows = []
    for value in STATUS_ORDER:
        count = int(status.eq(value).sum())
        rows.append(
            {
                "Status": STATUS_LABELS[value],
                "Count": count,
                "Percentage": _percentage(count, total),
            }
        )
    return pd.DataFrame(rows)


def _build_grouped_status_summary(
    df: pd.DataFrame,
    *,
    group_col: str,
    status_col: str,
    minimum_records: int,
    other_label: str = "Other",
) -> pd.DataFrame:
    groups = _safe_text_series(df, group_col, "Unknown")
    statuses = _normalise_status(df[status_col])

    counts = groups.value_counts()
    retained = set(counts[counts >= minimum_records].index)
    grouped = groups.where(groups.isin(retained), other_label)

    working = pd.DataFrame({"Group": grouped, "Status": statuses})
    table = pd.crosstab(working["Group"], working["Status"])
    for status in STATUS_ORDER:
        if status not in table.columns:
            table[status] = 0
    table = table[STATUS_ORDER]
    table["Total"] = table.sum(axis=1)
    table = table.sort_values("Total", ascending=False)

    output = pd.DataFrame({"Group": table.index, "Total": table["Total"].values})
    for status in STATUS_ORDER:
        output[STATUS_LABELS[status]] = (
            table[status] / table["Total"].where(table["Total"].ne(0), 1)
        ).values
    return output.reset_index(drop=True)


def _build_access_summary(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for column, label in ACCESS_FIELDS:
        count = int(_as_boolean(df[column]).sum()) if column in df.columns else 0
        rows.append({"Access characteristic": label, "Count": count})
    return pd.DataFrame(rows)


def create_audit_summary_workbook(
    reduced_df: pd.DataFrame,
    output_path: str | Path,
    *,
    faculty: str = "",
    school: str = "",
    audit_year: int | str | None = None,
    publisher_minimum: int = 10,
    publication_type_minimum: int = 5,
) -> AuditSummaryResult:
    """Create a stakeholder-facing DAS audit workbook with KPIs and charts."""
    if reduced_df is None or reduced_df.empty:
        raise ValueError("The reduced audit dataset is empty.")

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if output_path.suffix.lower() != ".xlsx":
        output_path = output_path.with_suffix(".xlsx")

    status_col = _resolve_status_column(reduced_df)
    statuses = _normalise_status(reduced_df[status_col])
    total = len(reduced_df)

    status_summary = _build_status_summary(reduced_df, status_col)
    has_publication_type = "publication_type" in reduced_df.columns
    publication_type_summary = (
        _build_grouped_status_summary(
            reduced_df,
            group_col="publication_type",
            status_col=status_col,
            minimum_records=publication_type_minimum,
        )
        if has_publication_type
        else pd.DataFrame()
    )
    publisher_summary = _build_grouped_status_summary(
        reduced_df,
        group_col="publisher",
        status_col=status_col,
        minimum_records=publisher_minimum,
    )
    access_summary = _build_access_summary(reduced_df)

    full_count = int(statuses.eq("FULL_STATEMENT_FOUND").sum())
    possible_count = int(statuses.eq("POSSIBLE_STATEMENT").sum())
    no_count = int(statuses.eq("NO_STATEMENT_FOUND").sum())
    undetermined_count = int(statuses.eq("UNDETERMINED").sum())
    open_count = (
        int(_as_boolean(reduced_df["openly_available"]).sum())
        if "openly_available" in reduced_df.columns
        else 0
    )

    wb = Workbook()
    summary_ws = wb.active
    summary_ws.title = "Summary"

    title = "DAS Finder audit summary"
    scope = " | ".join(
        item for item in (faculty.strip(), school.strip(), str(audit_year or "").strip()) if item
    )
    summary_ws["A1"] = title
    summary_ws["A1"].font = Font(size=18, bold=True, color="1F4E78")
    summary_ws["A2"] = scope
    summary_ws["A2"].font = Font(size=11, italic=True, color="666666")

    kpis = [
        ("Publications assessed", total, None),
        ("Full DAS found", full_count, _percentage(full_count, total)),
        ("Possible DAS", possible_count, _percentage(possible_count, total)),
        ("No DAS found", no_count, _percentage(no_count, total)),
        ("Undetermined", undetermined_count, _percentage(undetermined_count, total)),
        ("Open data identified", open_count, _percentage(open_count, total)),
    ]

    thin = Side(style="thin", color="D9E2F3")
    for idx, (label, count, pct) in enumerate(kpis):
        col = 1 + (idx % 3) * 3
        row = 4 + (idx // 3) * 4
        summary_ws.merge_cells(start_row=row, start_column=col, end_row=row, end_column=col + 1)
        summary_ws.cell(row=row, column=col, value=label)
        summary_ws.cell(row=row, column=col).font = Font(bold=True, color="FFFFFF")
        summary_ws.cell(row=row, column=col).fill = PatternFill("solid", fgColor="4472C4")
        summary_ws.cell(row=row, column=col).alignment = Alignment(horizontal="center")

        value = f"{count:,}" if pct is None else f"{count:,} ({pct:.1%})"
        summary_ws.merge_cells(start_row=row + 1, start_column=col, end_row=row + 2, end_column=col + 1)
        value_cell = summary_ws.cell(row=row + 1, column=col, value=value)
        value_cell.font = Font(size=16, bold=True, color="1F1F1F")
        value_cell.alignment = Alignment(horizontal="center", vertical="center")
        for r in range(row, row + 3):
            for c in range(col, col + 2):
                summary_ws.cell(r, c).border = Border(left=thin, right=thin, top=thin, bottom=thin)

    # Data tables supporting the charts, placed to the right of the dashboard.
    _write_dataframe(summary_ws, status_summary, start_row=14, start_col=10)
    for row in range(15, 15 + len(status_summary)):
        summary_ws.cell(row=row, column=12).number_format = "0.0%"

    _write_dataframe(summary_ws, access_summary, start_row=22, start_col=10)

    # Separate chart-only source ranges. Reversing the rows gives the requested
    # top-to-bottom order without reversing Excel's axes (which made bars grow
    # from the right). Keep these cells visible to Excel; they sit off-dashboard.
    _write_dataframe(summary_ws, _chart_order(status_summary), start_row=14, start_col=18)
    _write_dataframe(summary_ws, _chart_order(access_summary), start_row=22, start_col=18)

    if has_publication_type:
        _write_dataframe(summary_ws, publication_type_summary, start_row=32, start_col=10)
        for row in range(33, 33 + len(publication_type_summary)):
            for col in range(12, 16):
                summary_ws.cell(row=row, column=col).number_format = "0.0%"

    publisher_start = 35 + len(publication_type_summary)
    _write_dataframe(summary_ws, publisher_summary, start_row=publisher_start, start_col=10)
    if has_publication_type:
        _write_dataframe(summary_ws, _chart_order(publication_type_summary), start_row=32, start_col=18)
    _write_dataframe(summary_ws, _chart_order(publisher_summary), start_row=publisher_start, start_col=18)
    for row in range(publisher_start + 1, publisher_start + 1 + len(publisher_summary)):
        for col in range(12, 16):
            summary_ws.cell(row=row, column=col).number_format = "0.0%"

    _add_horizontal_bar_chart(
        summary_ws,
        title="DAS assessment outcome",
        data_min_row=14,
        data_max_row=14 + len(status_summary),
        category_col=18,
        data_cols=[19],
        anchor="A13",
        height=8,
        width=18,
        show_legend=False,
    )
    _add_horizontal_bar_chart(
        summary_ws,
        title="Data access characteristics (multiple selections possible)",
        data_min_row=22,
        data_max_row=22 + len(access_summary),
        category_col=18,
        data_cols=[19],
        anchor="A31",
        height=9,
        width=18,
        show_legend=False,
    )
    if has_publication_type:
        _add_horizontal_bar_chart(
            summary_ws,
            title=f"DAS outcome by publication type (n Ã¢â€°Â¥ {publication_type_minimum})",
            data_min_row=32,
            data_max_row=32 + len(publication_type_summary),
            category_col=18,
            data_cols=[20, 21, 22, 23],
            anchor="Q13",
            percent_axis=True,
            height=9,
            width=15,
        )
    _add_horizontal_bar_chart(
        summary_ws,
        title=f"DAS outcome by publisher (n Ã¢â€°Â¥ {publisher_minimum})",
        data_min_row=publisher_start,
        data_max_row=publisher_start + len(publisher_summary),
        category_col=18,
        data_cols=[20, 21, 22, 23],
        anchor="Q50",
        percent_axis=True,
        height=10,
        width=15,
    )

    summary_ws.freeze_panes = "A4"
    summary_ws.sheet_view.showGridLines = False
    for col in range(1, 9):
        summary_ws.column_dimensions[get_column_letter(col)].width = 19

    # Keep chart source data available to Excel. Source data is placed to the right
    # of the stakeholder dashboard rather than hidden, which avoids blank charts
    # after Excel workbook repair.
    for col in range(10, 16):
        summary_ws.column_dimensions[get_column_letter(col)].width = 18
    summary_ws.column_dimensions["R"].width = 32
    for col in range(19, 24):
        summary_ws.column_dimensions[get_column_letter(col)].width = 18

    reduced_ws = wb.create_sheet("Reduced audit")
    _write_dataframe(reduced_ws, reduced_df)
    _add_excel_table(
        reduced_ws,
        "ReducedAuditTable",
        1,
        1,
        len(reduced_df) + 1,
        len(reduced_df.columns),
    )
    reduced_ws.freeze_panes = "A2"
    _autofit(reduced_ws)

    publisher_ws = wb.create_sheet("Publisher summary")
    _write_dataframe(publisher_ws, publisher_summary)
    _add_excel_table(
        publisher_ws,
        "PublisherSummaryTable",
        1,
        1,
        len(publisher_summary) + 1,
        len(publisher_summary.columns),
    )
    for row in publisher_ws.iter_rows(min_row=2, min_col=3, max_col=6):
        for cell in row:
            cell.number_format = "0.0%"
    publisher_ws.freeze_panes = "A2"
    _autofit(publisher_ws)

    if has_publication_type:
        pub_type_ws = wb.create_sheet("Publication type summary")
        _write_dataframe(pub_type_ws, publication_type_summary)
        _add_excel_table(
            pub_type_ws,
            "PublicationTypeSummaryTable",
            1,
            1,
            len(publication_type_summary) + 1,
            len(publication_type_summary.columns),
        )
        for row in pub_type_ws.iter_rows(min_row=2, min_col=3, max_col=6):
            for cell in row:
                cell.number_format = "0.0%"
        pub_type_ws.freeze_panes = "A2"
        _autofit(pub_type_ws)

    definitions_ws = wb.create_sheet("Definitions")
    definitions = [
        ("Publications assessed", "All records included in the exported audit dataset."),
        ("Full DAS found", "A conclusive Data Availability Statement was identified."),
        ("Possible DAS", "Relevant wording was identified but the result requires review."),
        ("No DAS found", "No qualifying statement was identified in the assessed evidence."),
        ("Undetermined", "The publication could not be assessed conclusively, often because retrieval was incomplete."),
        ("Open data identified", "The openly_available field is true."),
        ("Publication type chart", (
            f"Publication types with fewer than {publication_type_minimum} records are grouped as Other."
            if has_publication_type
            else "Not produced because publication_type is not currently present in the DAS Finder assessment queue."
        )),
        ("Publisher chart", f"Publishers with fewer than {publisher_minimum} records are grouped as Other."),
        ("Access characteristics", "Categories are not mutually exclusive; one publication may have several access characteristics."),
        ("Percentages", "Headline percentages use all publications assessed as the denominator. Grouped charts use the relevant group total."),
    ]
    definitions_df = pd.DataFrame(definitions, columns=["Term", "Definition"])
    _write_dataframe(definitions_ws, definitions_df)
    _add_excel_table(definitions_ws, "DefinitionsTable", 1, 1, len(definitions_df) + 1, 2)
    definitions_ws.freeze_panes = "A2"
    definitions_ws.column_dimensions["A"].width = 30
    definitions_ws.column_dimensions["B"].width = 100
    for row in definitions_ws.iter_rows(min_row=2, max_col=2):
        row[1].alignment = Alignment(wrap_text=True, vertical="top")

    wb.save(output_path)

    return AuditSummaryResult(
        workbook_path=output_path,
        row_count=total,
        full_statement_count=full_count,
        possible_statement_count=possible_count,
        no_statement_count=no_count,
        undetermined_count=undetermined_count,
        openly_available_count=open_count,
    )




