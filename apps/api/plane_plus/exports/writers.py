# SPDX-License-Identifier: AGPL-3.0-only
"""Écriture des tableaux en CSV ou XLSX, avec les briques de Plane (protection CSV, openpyxl)."""

import csv
import io
import re
import zipfile
from datetime import date, datetime

from openpyxl import Workbook
from openpyxl.styles import Font

from plane.utils.csv_utils import sanitize_csv_row

from .registry import ExportTable, RenderedFile

CONTENT_TYPES = {
    "csv": "text/csv; charset=utf-8",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "zip": "application/zip",
}


def _cell(value):
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, (list, tuple)):
        return ", ".join(str(v) for v in value)
    return value


def _safe_name(title: str, limit: int) -> str:
    return (re.sub(r"[\\/*?:\[\]]", "-", title).strip() or "export")[:limit]


def table_to_csv(table: ExportTable) -> bytes:
    output = io.StringIO()
    # Point-virgule : séparateur attendu par Excel en français.
    writer = csv.writer(output, delimiter=";")
    writer.writerow(sanitize_csv_row(list(table.columns)))
    for row in table.rows:
        writer.writerow(sanitize_csv_row([_cell(v) for v in row]))
    # BOM UTF-8 : Excel reconnaît alors les accents.
    return ("﻿" + output.getvalue()).encode("utf-8")


def tables_to_xlsx(tables: list[ExportTable]) -> bytes:
    workbook = Workbook()
    workbook.remove(workbook.active)
    for table in tables:
        sheet = workbook.create_sheet(_safe_name(table.title, 31))
        sheet.append(list(table.columns))
        for cell in sheet[1]:
            cell.font = Font(bold=True)
        for row in table.rows:
            sheet.append([_cell(v) for v in row])
        sheet.freeze_panes = "A2"
        for index, column in enumerate(table.columns, start=1):
            width = max([len(str(column))] + [len(str(_cell(r[index - 1]))) for r in table.rows[:500]])
            sheet.column_dimensions[sheet.cell(row=1, column=index).column_letter].width = min(max(width + 2, 8), 60)
    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()


def write_tables(tables: list[ExportTable], file_format: str, stem: str) -> RenderedFile:
    rows = sum(len(t.rows) for t in tables)
    if file_format == "xlsx":
        return RenderedFile(f"{stem}.xlsx", tables_to_xlsx(tables), CONTENT_TYPES["xlsx"], rows)
    if file_format == "csv":
        if len(tables) == 1:
            return RenderedFile(f"{stem}.csv", table_to_csv(tables[0]), CONTENT_TYPES["csv"], rows)
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            for table in tables:
                archive.writestr(f"{_safe_name(table.title, 80)}.csv", table_to_csv(table))
        return RenderedFile(f"{stem}.zip", buffer.getvalue(), CONTENT_TYPES["zip"], rows)
    raise ValueError(f"Format non pris en charge : {file_format}")
