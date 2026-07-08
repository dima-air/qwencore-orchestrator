"""
@file: import_data.py
@description: Эндпоинты импорта и периодов модуля СЦО
@dependencies: FastAPI, importer
@created: 2025-03-17
"""

from collections import defaultdict
from datetime import date
from typing import Literal

from fastapi import APIRouter, Query

from app.db.session import SessionLocal
from app.sco.models import ScoWeeklySummary, ScoWeekPeriod
from app.sco.services.importer import run_import

router = APIRouter()

MONTH_NAMES = [
    "",
    "Январь",
    "Февраль",
    "Март",
    "Апрель",
    "Май",
    "Июнь",
    "Июль",
    "Август",
    "Сентябрь",
    "Октябрь",
    "Ноябрь",
    "Декабрь",
]


@router.post("/import")
async def post_import(
    skip_itogo: bool = Query(True, description="Пропускать строку Итого"),
):
    """Запускает импорт Excel из Doc/In/ в БД. Возвращает список импортированных недель."""
    result = run_import(skip_itogo=skip_itogo)
    return {"imported": result, "count": len(result)}


def _get_weeks_in_month(year: int, month: int) -> tuple[date, date]:
    """Начало и конец месяца."""
    from calendar import monthrange

    last_day = monthrange(year, month)[1]
    return date(year, month, 1), date(year, month, last_day)


def _get_weeks_in_quarter(year: int, quarter: int) -> tuple[date, date]:
    """Начало и конец квартала."""
    start_month = (quarter - 1) * 3 + 1
    end_month = quarter * 3
    from calendar import monthrange

    last_day = monthrange(year, end_month)[1]
    return date(year, start_month, 1), date(year, end_month, last_day)


PERIOD_GRANULARITY = Literal["week", "month", "quarter", "year"]


@router.get("/periods")
async def get_periods(
    granularity: PERIOD_GRANULARITY = Query("week", description="week | month | quarter | year"),
):
    """
    Возвращает список периодов.
    - week: по неделям (week_id)
    - month: по месяцам (агрегация недель)
    - quarter: по кварталам (агрегация недель)
    - year: по календарным годам (недели с start_date в этом году)
    """
    with SessionLocal() as session:
        weeks = session.query(ScoWeekPeriod).order_by(ScoWeekPeriod.start_date.asc()).all()
        if not weeks:
            return {"periods": [], "granularity": granularity}

        ids_with_flow = {
            r[0]
            for r in session.query(ScoWeeklySummary.week_id)
            .filter(
                ScoWeeklySummary.metric_name == "Входной поток (всего)",
                ScoWeeklySummary.value > 0,
            )
            .distinct()
            .all()
        }

        if granularity == "week":
            return {
                "periods": [
                    {
                        "id": f"week:{p.id}",
                        "week_id": p.id,
                        "label": p.label,
                        "start_date": p.start_date.isoformat(),
                        "end_date": p.end_date.isoformat(),
                        "has_data": p.id in ids_with_flow,
                    }
                    for p in reversed(weeks)
                ],
                "granularity": "week",
            }

        if granularity == "month":
            from calendar import monthrange

            by_month: dict[tuple[int, int], set] = defaultdict(set)
            for wp in weeks:
                # Неделя входит в месяц, если пересекается с ним (макс. 2 месяца)
                for d in (wp.start_date, wp.end_date):
                    y, m = d.year, d.month
                    ms, me = date(y, m, 1), date(y, m, monthrange(y, m)[1])
                    if wp.start_date <= me and wp.end_date >= ms:
                        by_month[(y, m)].add(wp.id)
            periods = []
            for (y, m), week_id_set in sorted(by_month.items(), reverse=True):
                week_ids = list(week_id_set)
                start_d, end_d = _get_weeks_in_month(y, m)
                periods.append(
                    {
                        "id": f"month:{y}-{m:02d}",
                        "week_ids": week_ids,
                        "label": f"{MONTH_NAMES[m]} {y}",
                        "start_date": start_d.isoformat(),
                        "end_date": end_d.isoformat(),
                        "has_data": any(wid in ids_with_flow for wid in week_ids),
                    }
                )
            return {"periods": periods, "granularity": "month"}

        if granularity == "quarter":
            by_quarter: dict[tuple[int, int], list] = defaultdict(list)
            for wp in weeks:
                q = (wp.start_date.month - 1) // 3 + 1
                by_quarter[(wp.start_date.year, q)].append(wp)
            periods = []
            for (y, q), wps in sorted(by_quarter.items(), reverse=True):
                week_ids = [w.id for w in wps]
                start_d, end_d = _get_weeks_in_quarter(y, q)
                periods.append(
                    {
                        "id": f"quarter:{y}-Q{q}",
                        "week_ids": week_ids,
                        "label": f"Q{q} {y}",
                        "start_date": start_d.isoformat(),
                        "end_date": end_d.isoformat(),
                        "has_data": any(wid in ids_with_flow for wid in week_ids),
                    }
                )
            return {"periods": periods, "granularity": "quarter"}

        if granularity == "year":
            by_year: dict[int, list] = defaultdict(list)
            for wp in weeks:
                by_year[wp.start_date.year].append(wp)
            periods = []
            for y, wps in sorted(by_year.items(), reverse=True):
                week_ids = [w.id for w in wps]
                start_d, end_d = date(y, 1, 1), date(y, 12, 31)
                periods.append(
                    {
                        "id": f"year:{y}",
                        "week_ids": week_ids,
                        "label": str(y),
                        "start_date": start_d.isoformat(),
                        "end_date": end_d.isoformat(),
                        "has_data": any(wid in ids_with_flow for wid in week_ids),
                    }
                )
            return {"periods": periods, "granularity": "year"}

        return {"periods": [], "granularity": granularity}
