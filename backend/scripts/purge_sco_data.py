#!/usr/bin/env python3
"""
Удаляет операционные данные модуля СЦО из БД (недели, KPI, дневные/недельные агрегаты,
реестр групп, журнал синхронизаций). Подключения АИХ ИТ, LLM и шаблоны промптов не трогает.

Запуск из каталога smartlms/backend:
  PYTHONPATH=. python scripts/purge_sco_data.py --yes

После очистки загрузите данные только через синхронизацию CSV / импорт отчётов.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_BACKEND))

from sqlalchemy.orm import Session  # noqa: E402

from app.db.session import SessionLocal  # noqa: E402
from app.sco.models import (  # noqa: E402
    ScoDailyMetric,
    ScoGroupRegistry,
    ScoQualityExtended,
    ScoQualityKpi,
    ScoSyncJob,
    ScoWeekPeriod,
    ScoWeeklySummary,
)


def purge_sco_operational_data(db: Session) -> dict[str, int]:
    """Удаляет строки в порядке, совместимом с FK."""
    n: dict[str, int] = {}
    n["sco_weekly_summaries"] = db.query(ScoWeeklySummary).delete(synchronize_session=False)
    n["sco_daily_metrics"] = db.query(ScoDailyMetric).delete(synchronize_session=False)
    n["sco_quality_kpi"] = db.query(ScoQualityKpi).delete(synchronize_session=False)
    n["sco_quality_extended"] = db.query(ScoQualityExtended).delete(synchronize_session=False)
    n["sco_week_periods"] = db.query(ScoWeekPeriod).delete(synchronize_session=False)
    n["sco_group_registry"] = db.query(ScoGroupRegistry).delete(synchronize_session=False)
    n["sco_sync_jobs"] = db.query(ScoSyncJob).delete(synchronize_session=False)
    db.commit()
    return n


def main() -> None:
    p = argparse.ArgumentParser(description="Очистка операционных данных СЦО (без демо-сидов).")
    p.add_argument(
        "--yes",
        action="store_true",
        help="Подтвердить удаление без интерактива",
    )
    args = p.parse_args()
    if not args.yes:
        print("Укажите --yes для выполнения удаления.", file=sys.stderr)
        sys.exit(1)

    db = SessionLocal()
    try:
        counts = purge_sco_operational_data(db)
        print("Удалено строк:")
        for k, v in counts.items():
            print(f"  {k}: {v}")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
