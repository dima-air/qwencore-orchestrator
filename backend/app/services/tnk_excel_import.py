"""
@file: tnk_excel_import.py
@description: Импорт строк каталога ТНК из Excel (общая логика для API и скриптов).
@dependencies: io, openpyxl, sqlalchemy
@created: 2026-03-26
"""

from __future__ import annotations

import io
from pathlib import Path

from openpyxl import load_workbook
from sqlalchemy.orm import Session

from app.models.tnk_catalog_entry import TnkCatalogEntry


def _resolve_sheet_name(wb: object, sheet_tnk: str) -> str:
    """Если запрошен лист «ТНК» по умолчанию и его нет — берём первый лист книги."""
    names: list[str] = list(wb.sheetnames)  # type: ignore[attr-defined]
    if sheet_tnk in names:
        return sheet_tnk
    if sheet_tnk == "ТНК" and names:
        return names[0]
    raise ValueError(f"Лист «{sheet_tnk}» не найден. Доступны: {names}")


def import_tnk_catalog_from_bytes(
    db: Session,
    raw: bytes,
    *,
    catalog_type: str = "sdo",
    sheet_tnk: str = "ТНК",
) -> int:
    """
    Импорт из Excel «ТНК+Исполнители» / «База данных ТНК СДО» (гибкие имена колонок).
    Возвращает число импортированных строк.
    """
    wb = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    try:
        resolved = _resolve_sheet_name(wb, sheet_tnk)
        ws = wb[resolved]
        rows = list(ws.iter_rows(values_only=True))
    finally:
        wb.close()

    if not rows:
        return 0
    header = [str(c).strip() if c is not None else "" for c in rows[0]]

    def col(*names: str) -> int | None:
        """Длинные имена колонок проверяются раньше, короткие («ТНК», «Тип») — только точное совпадение."""
        sorted_names = sorted({str(n) for n in names}, key=len, reverse=True)
        for i, h in enumerate(header):
            hl = str(h).strip().lower().replace("\n", " ") if h is not None else ""
            if not hl:
                continue
            for n in sorted_names:
                nl = n.lower().strip()
                if not nl:
                    continue
                if nl == hl:
                    return i
                if len(nl) >= 5 and nl in hl:
                    return i
                if len(nl) < 5 and nl == hl:
                    return i
        return None

    idx_proc = col("Процесс", "process")
    idx_sub = col("Подпроцесс", "subprocess")
    idx_work = col("Вид выполненных работ", "вид работ", "work")
    idx_name = col("Название", "name", "task name")
    idx_tnk = col("Наименование ТНК", "ТНК", "tnk")
    idx_assign = col("Рабочая группа", "assignment")
    idx_res = col("Решение", "resolution")
    idx_short = col("Краткое описание", "short")
    idx_full = col("Полное описание", "full")
    idx_qty = col("Количество", "quantity", "pack")
    idx_sys = col("Система", "system")
    idx_typ = col("Тип системы", "Тип", "type")
    idx_cat = col("Тип каталога", "catalog type", "catalog_type")
    idx_assignee = col("Код исполнителя", "assignee code", "assignee")
    idx_sort = col("Порядок", "sort", "sort_order")

    if idx_sub is None or idx_tnk is None:
        raise ValueError("Нужны колонки Подпроцесс и Наименование ТНК (или аналоги).")
    if idx_work is None and idx_name is None:
        raise ValueError(
            "Нужна колонка «Вид выполненных работ» или «Название» (название задачи для каталога)."
        )

    imported = 0
    for r in rows[1:]:
        if not r or all(v is None or str(v).strip() == "" for v in r):
            continue

        def cell(i: int | None) -> str:
            if i is None or i >= len(r):
                return ""
            v = r[i]
            return "" if v is None else str(v).strip()

        subprocess_name = cell(idx_sub)
        work_kind = cell(idx_work) if idx_work is not None else ""
        if not work_kind and idx_name is not None:
            work_kind = cell(idx_name)
        tnk_name = cell(idx_tnk)
        if not subprocess_name or not work_kind or not tnk_name:
            continue
        process_name = cell(idx_proc) if idx_proc is not None else subprocess_name
        assignment = cell(idx_assign) if idx_assign is not None else "СЦО-СДО-ЭКС"
        qty_s = cell(idx_qty)
        try:
            pack_quantity = max(1, int(float(qty_s))) if qty_s else 1
        except ValueError:
            pack_quantity = 1

        row_cat = cell(idx_cat) if idx_cat is not None else ""
        row_catalog_type = row_cat.strip() if row_cat else catalog_type
        if not row_catalog_type:
            row_catalog_type = catalog_type

        sort_s = cell(idx_sort) if idx_sort is not None else ""
        sort_order = 0
        if sort_s:
            try:
                sort_order = int(float(sort_s))
            except ValueError:
                sort_order = 0

        row = TnkCatalogEntry(
            catalog_type=row_catalog_type[:32],
            system_name=cell(idx_sys) or None,
            system_type=cell(idx_typ) or None,
            process_name=process_name,
            subprocess_name=subprocess_name,
            work_kind=work_kind,
            tnk_name=tnk_name,
            assignment=assignment,
            assignee_code_hint=cell(idx_assignee) or None,
            resolution=cell(idx_res) or None,
            short_description=cell(idx_short) or None,
            full_description=cell(idx_full) or None,
            pack_quantity=pack_quantity,
            sort_order=sort_order,
        )
        db.add(row)
        imported += 1
    return imported


def import_tnk_catalog_from_path(
    db: Session,
    path: Path,
    *,
    catalog_type: str = "sdo",
    sheet_tnk: str = "ТНК",
) -> int:
    raw = path.read_bytes()
    return import_tnk_catalog_from_bytes(db, raw, catalog_type=catalog_type, sheet_tnk=sheet_tnk)
