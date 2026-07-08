#!/usr/bin/env python3
"""
@file: import_doc_reference_data.py
@description: Импорт справочников ТНК и исполнителей из Doc/Сервер — копия/static для модуля «Списание трудозатрат».
@dependencies: pathlib, sqlalchemy, app.services.tnk_excel_import, app.services.executor_xlsx_import
@created: 2026-03-26

Запуск из каталога backend:
  PYTHONPATH=. python scripts/import_doc_reference_data.py
  PYTHONPATH=. python scripts/import_doc_reference_data.py --replace

По умолчанию читает:
  - База данных ТНК СДО.xlsx (первый лист, если нет «ТНК») — режим по подпроцессу
  - ТНК+Исполнители.xlsx, лист «ТНК» — режим по системе (КДК, СДО, …)
  - ТНК+Исполнители.xlsx, лист «Исполнители»
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_BACKEND = Path(__file__).resolve().parents[1]  # .../smartlms/backend
_REPO_PY = Path(__file__).resolve().parents[3]  # .../PY (scripts → backend → smartlms → PY)
_DEFAULT_STATIC = _REPO_PY / "Doc" / "Сервер — копия" / "static"

sys.path.insert(0, str(_BACKEND))

from sqlalchemy.orm import Session  # noqa: E402

from app.db.session import SessionLocal  # noqa: E402
from app.models.executor import Executor  # noqa: E402
from app.models.labor_order import LaborOrder  # noqa: E402
from app.models.tnk_catalog_entry import TnkCatalogEntry  # noqa: E402
from app.services.executor_xlsx_import import import_executors_from_bytes  # noqa: E402
from app.services.tnk_excel_import import import_tnk_catalog_from_bytes  # noqa: E402


def _replace_labor_seed_data(db: Session) -> None:
    """Удаляет наряды, исполнителей и строки каталога ТНК (sdo) перед повторным импортом."""
    db.query(LaborOrder).delete(synchronize_session=False)
    db.query(Executor).delete(synchronize_session=False)
    db.query(TnkCatalogEntry).filter(TnkCatalogEntry.catalog_type == "sdo").delete(
        synchronize_session=False
    )


def main() -> None:
    p = argparse.ArgumentParser(description="Импорт ТНК и исполнителей из Doc/static (hello1.py).")
    p.add_argument(
        "--static-dir",
        type=Path,
        default=_DEFAULT_STATIC,
        help=f"Каталог со static (по умолчанию: {_DEFAULT_STATIC})",
    )
    p.add_argument(
        "--sdo-db-xlsx",
        type=Path,
        default=None,
        help="База данных ТНК СДО.xlsx (по умолчанию: <static>/База данных ТНК СДО.xlsx)",
    )
    p.add_argument(
        "--tnk-users-xlsx",
        type=Path,
        default=None,
        help="ТНК+Исполнители.xlsx (по умолчанию: <static>/ТНК+Исполнители.xlsx)",
    )
    p.add_argument(
        "--replace",
        action="store_true",
        help="Перед импортом удалить labor_orders, executors и tnk_catalog_entries (catalog_type=sdo)",
    )
    p.add_argument("--catalog-type", type=str, default="sdo", help="catalog_type для строк ТНК")
    args = p.parse_args()

    static = args.static_dir.resolve()
    sdo_path = (args.sdo_db_xlsx or static / "База данных ТНК СДО.xlsx").resolve()
    combo_path = (args.tnk_users_xlsx or static / "ТНК+Исполнители.xlsx").resolve()

    if not static.is_dir():
        print(f"Ошибка: каталог не найден: {static}", file=sys.stderr)
        sys.exit(1)

    db = SessionLocal()
    try:
        if args.replace:
            _replace_labor_seed_data(db)
            db.commit()
            print("Очищены labor_orders, executors, tnk_catalog_entries (catalog_type=sdo).")

        total_tnk = 0
        if sdo_path.is_file():
            raw = sdo_path.read_bytes()
            n = import_tnk_catalog_from_bytes(
                db, raw, catalog_type=args.catalog_type, sheet_tnk="ТНК"
            )
            total_tnk += n
            print(f"База данных ТНК СДО: импортировано строк {n} (лист по умолчанию / первый).")
        else:
            print(f"Пропуск (нет файла): {sdo_path}")

        if combo_path.is_file():
            raw_combo = combo_path.read_bytes()
            n2 = import_tnk_catalog_from_bytes(
                db, raw_combo, catalog_type=args.catalog_type, sheet_tnk="ТНК"
            )
            total_tnk += n2
            print(f"ТНК+Исполнители (лист ТНК): импортировано строк {n2}.")
            imp, upd = import_executors_from_bytes(db, raw_combo, sheet_name="Исполнители")
            print(f"Исполнители: новых {imp}, обновлено {upd}.")
        else:
            print(f"Пропуск (нет файла): {combo_path}")

        db.commit()
        print(f"Итого строк каталога ТНК добавлено за этот запуск: {total_tnk}.")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
