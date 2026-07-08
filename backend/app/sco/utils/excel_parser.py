"""
@file: excel_parser.py
@description: Универсальный парсер xlsx файлов СЦО
@dependencies: openpyxl
@created: 2025-03-17
"""

from pathlib import Path
from typing import Any
import openpyxl


def read_sheet(path: Path, sheet_name: str | None = None) -> list[list[Any]]:
    """Читает лист Excel, возвращает список строк (списков ячеек)."""
    wb = openpyxl.load_workbook(path, data_only=True)
    try:
        ws = wb[sheet_name] if sheet_name else wb.active
        return [[cell.value for cell in row] for row in ws.iter_rows()]
    finally:
        wb.close()


def detect_file_type(filename: str) -> str:
    """Определяет тип файла: report, report_extended, weekly, annual (и «количественн…» → weekly)."""
    name = filename.lower()
    if name.startswith("качаство"):  # опечатка вместо «качество»
        return "report"
    if name.startswith("качество"):
        return "report"
    if name.startswith("количество"):
        return "report_extended"
    if "report (1)" in name or "report(1)" in name or "report_ext" in name:
        return "report_extended"
    if name.startswith("report") and name.endswith((".xlsx", ".xls")):
        return "report"
    if ("отчёт" in name or "отчет" in name) and "год" in name:
        return "annual"
    if "цс сцо" in name or "цс_сцо" in name or name.startswith("weekly_"):
        return "weekly"
    if "отчёт" in name or "отчет" in name:
        return "annual"
    if "количественн" in name:
        return "weekly"
    return "unknown"
