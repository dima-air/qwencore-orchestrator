"""
@file: xlsx_ids.py
@description: Извлечение целочисленных ID из первого столбца Excel (как в legacy pandas).
@dependencies: openpyxl
@created: 2026-03-24
"""

from pathlib import Path

from openpyxl import load_workbook


def extract_ids_first_column(path: Path, *, max_ids: int = 50_000) -> list[int]:
    """Первая колонка: пропуск строки-заголовка «ID», остальное — int."""
    wb = load_workbook(filename=path, read_only=True, data_only=True)
    try:
        ws = wb.active
        ids: list[int] = []
        for row_idx, row in enumerate(ws.iter_rows(min_row=1, max_col=1, values_only=True)):
            if len(ids) >= max_ids:
                break
            v = row[0] if row else None
            if v is None:
                continue
            if row_idx == 0 and isinstance(v, str) and v.strip().upper() == "ID":
                continue
            try:
                ids.append(int(v))
            except (TypeError, ValueError):
                continue
        return ids
    finally:
        wb.close()
