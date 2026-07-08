#!/usr/bin/env python3
"""
@file: seed_labor_data.py
@description: Импорт каталога ТНК и исполнителей из Excel (Doc/Сервер — копия/static).
@dependencies: openpyxl, sqlalchemy
@created: 2026-03-28

Запуск из каталога backend с заданным PYTHONPATH:
  PYTHONPATH=. python scripts/seed_labor_data.py --tnk-xlsx "/path/База данных ТНК СДО.xlsx" --users-xlsx "/path/ТНК+Исполнители.xlsx"
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# noqa: E402 — путь до app
_BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_BACKEND))

from openpyxl import load_workbook  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.db.session import SessionLocal  # noqa: E402
from app.models.executor import Executor  # noqa: E402
from app.models.labor_order import LaborOrder  # noqa: E402
from app.models.tnk_catalog_entry import TnkCatalogEntry  # noqa: E402
from app.services.executor_xlsx_import import import_executors_from_path  # noqa: E402


def _import_tnk_sdo(db: Session, path: Path) -> int:
    wb = load_workbook(path, read_only=True, data_only=True)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return 0
    header = [str(c).strip() if c is not None else "" for c in rows[0]]
    col = {h: i for i, h in enumerate(header)}
    n = 0
    for r in rows[1:]:
        if not r:
            continue

        def g(name: str) -> str:
            i = col.get(name)
            if i is None or i >= len(r):
                return ""
            v = r[i]
            return "" if v is None else str(v).strip()

        sub = g("Подпроцесс")
        work = g("Вид выполненных работ")
        tnk = g("Наименование ТНК (подробное)") or g("ТНК")
        if not sub or not work or not tnk:
            continue
        qty_raw = g("Количество")
        try:
            pq = max(1, int(float(qty_raw))) if qty_raw else 1
        except ValueError:
            pq = 1
        row = TnkCatalogEntry(
            catalog_type="sdo",
            process_name=g("Процесс") or sub,
            subprocess_name=sub,
            work_kind=work,
            tnk_name=tnk,
            assignment=g("Рабочая группа") or "СЦО-СДО-ЭКС",
            resolution=g("Решение") or None,
            short_description=g("Краткое описание") or None,
            full_description=g("Полное описание") or None,
            pack_quantity=pq,
        )
        db.add(row)
        n += 1
    return n


def _import_executors(db: Session, path: Path) -> int:
    try:
        imported, updated = import_executors_from_path(db, path)
    except ValueError:
        return 0
    return imported + updated


def _replace_labor_seed_data(db: Session) -> None:
    """Удаляет наряды, исполнителей и строки каталога ТНК (sdo) перед повторным импортом."""
    db.query(LaborOrder).delete(synchronize_session=False)
    db.query(Executor).delete(synchronize_session=False)
    db.query(TnkCatalogEntry).filter(TnkCatalogEntry.catalog_type == "sdo").delete(
        synchronize_session=False
    )


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--tnk-xlsx", type=Path, help="База данных ТНК СДО.xlsx")
    p.add_argument("--users-xlsx", type=Path, help="ТНК+Исполнители.xlsx")
    p.add_argument(
        "--replace",
        action="store_true",
        help="Перед импортом удалить существующие наряды, исполнителей и ТНК catalog_type=sdo",
    )
    args = p.parse_args()
    db = SessionLocal()
    try:
        if args.replace:
            _replace_labor_seed_data(db)
            print("Очищены labor_orders, executors, tnk_catalog_entries (catalog_type=sdo).")
        total = 0
        if args.tnk_xlsx and args.tnk_xlsx.is_file():
            total += _import_tnk_sdo(db, args.tnk_xlsx)
            print(f"ТНК (sdo): импортировано строк {total}")
        if args.users_xlsx and args.users_xlsx.is_file():
            m = _import_executors(db, args.users_xlsx)
            print(f"Исполнители: импортировано {m}")
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    main()
