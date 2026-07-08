"""
@file: tnk_excel_export.py
@description: Выгрузка каталога ТНК в Excel (колонки согласованы с tnk_excel_import для round-trip).
@dependencies: io, openpyxl, sqlalchemy.orm
@created: 2026-03-26
"""

from __future__ import annotations

import io

from openpyxl import Workbook

from app.models.tnk_catalog_entry import TnkCatalogEntry

# Заголовки в том же духе, что и импорт (tnk_excel_import.col)
_EXPORT_HEADERS: tuple[str, ...] = (
    "Тип каталога",
    "Процесс",
    "Подпроцесс",
    "Система",
    "Тип системы",
    "Вид выполненных работ",
    "Наименование ТНК",
    "Рабочая группа",
    "Код исполнителя",
    "Решение",
    "Краткое описание",
    "Полное описание",
    "Количество",
    "Порядок",
)


def export_tnk_catalog_entries_to_xlsx_bytes(rows: list[TnkCatalogEntry]) -> bytes:
    """Формирует .xlsx в памяти; лист «ТНК»."""
    wb = Workbook(write_only=True)
    ws = wb.create_sheet("ТНК")
    ws.append(list(_EXPORT_HEADERS))
    for r in rows:
        ws.append(
            [
                r.catalog_type,
                r.process_name,
                r.subprocess_name,
                r.system_name or "",
                r.system_type or "",
                r.work_kind,
                r.tnk_name,
                r.assignment,
                r.assignee_code_hint or "",
                r.resolution or "",
                r.short_description or "",
                r.full_description or "",
                r.pack_quantity,
                r.sort_order,
            ]
        )
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
