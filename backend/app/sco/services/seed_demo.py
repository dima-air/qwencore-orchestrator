"""
@file: seed_demo.py
@description: Синтетические демо-данные СЦО (12 недель); вызывается только если SCO_DEMO_SEED_ENABLED=true и DEBUG=true.
              Рабочий источник — CSV (синхронизация АИХ ИТ) и импорт отчётов, не этот сид.
@dependencies: hashlib, sqlalchemy, app.sco.models, app.sco.services.db_repository
@created: 2026-03-26
"""

from __future__ import annotations

import hashlib
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.sco.models import (
    ScoDailyMetric,
    ScoGroupRegistry,
    ScoQualityExtended,
    ScoQualityKpi,
    ScoWeeklySummary,
    ScoWeekPeriod,
)
from app.sco.services.db_repository import ensure_week_period
from app.sco.utils.date_utils import format_daily_metric_date, week_monday

DEMO_GROUP_NAMES: tuple[str, ...] = (
    "СЦО-АОСШ-ИО-ПП",
    "СЦО-АСКТУ-ИО-ПП",
    "СЦО-АСПТ-ИО-ПП",
    "СЦО-КОСОТ-ИО-ПП",
    "СЦО-КДК-ИО-ПП",
    "СЦО-СДО-ВЕБИНАРЫ",
    "СЦО-СДО-ИО-ПП",
    "СЦО-СДО-ФРОНТ",
    "СЦО-СДО-ЭКС",
    "СЦО-СЖК-ИО-ПП",
    "СЦО-ЦДМТО-ИО-ПП",
    "СЦО-СПК-ИО-ПП",
    "СЦО-ОЦЕНКА-ИО-ПП",
    "СЦО-ОЦЕНКА-ЭКС",
    "СЦО-БАЗА-ЗНАНИЙ-ИО-ПП",
    "СЦО-ЗВЕНО-ИО-ПП",
    "СЦО-СОБЫТИЯ-ИО-ПП",
    "СЦО-ЧПР-ИО-ПП",
)

DEMO_SOURCE = "demo_seed"

_WEEKLY_METRIC_KEYS: tuple[str, ...] = (
    "Входной поток (всего)",
    "Цифровые сервисы (всего)",
    "Роботы",
    "Чат-боты",
    "АС ОЗ",
    "не АС ОЗ",
    "Цифровые сервисы АС ОЗ",
    "Цифровые сервисы не АС ОЗ",
    "Самостоятельность",
)


def _u01(week_idx: int, salt: str) -> float:
    h = hashlib.sha256(f"{week_idx}:{salt}".encode()).hexdigest()
    return (int(h[:8], 16) % 1_000_000) / 1_000_000.0


def _between(week_idx: int, salt: str, lo: float, hi: float) -> float:
    return lo + (hi - lo) * _u01(week_idx, salt)


def _clear_sco_demo(session: Session) -> None:
    session.execute(delete(ScoWeeklySummary))
    session.execute(delete(ScoDailyMetric))
    session.execute(delete(ScoQualityExtended))
    session.execute(delete(ScoQualityKpi))
    session.execute(delete(ScoWeekPeriod))
    session.execute(delete(ScoGroupRegistry))
    session.flush()


def _ensure_demo_groups(session: Session) -> None:
    now = datetime.now(UTC).isoformat()
    existing = {
        r.name
        for r in session.query(ScoGroupRegistry).filter(
            ScoGroupRegistry.name.in_(DEMO_GROUP_NAMES)
        ).all()
    }
    for name in DEMO_GROUP_NAMES:
        if name in existing:
            continue
        session.add(
            ScoGroupRegistry(
                name=name,
                source=DEMO_SOURCE,
                enabled=1,
                is_new=0,
                first_seen_at=now,
            )
        )


def seed_demo_data(session: Session, *, replace: bool = True) -> dict[str, int | list[str]]:
    """
    Заполняет БД демо-данными СЦО за последние 12 полных недель (по понедельникам).

    При replace=True удаляет прежние строки sco_week_periods (и связанные) и группы demo_seed.
    """
    if replace:
        _clear_sco_demo(session)

    _ensure_demo_groups(session)

    today = date.today()
    monday_current = week_monday(today)
    weeks_created = 0

    for wk in range(12):
        week_idx = 11 - wk
        start = monday_current - timedelta(weeks=week_idx)
        week = ensure_week_period(session, start)
        wid = week.id

        base_flow = int(_between(week_idx, "flow", 880, 1180))

        for gi, group in enumerate(DEMO_GROUP_NAMES):
            qf = round(_between(week_idx, f"q{gi}", 0.92, 0.99), 4)
            tf = round(_between(week_idx, f"t{gi}", 0.90, 0.98), 4)
            of_ = round(_between(week_idx, f"o{gi}", 0.88, 0.97), 4)
            ind_f = round(_between(week_idx, f"i{gi}", 0.85, 0.96), 4)
            session.add(
                ScoQualityKpi(
                    week_id=wid,
                    group_name=group,
                    total_plan=float(800 + gi * 50),
                    total_fact=float(780 + gi * 48 + week_idx * 3),
                    quality_fact=qf,
                    quality_plan_pct=0.95,
                    timeliness_fact=tf,
                    timeliness_plan_pct=0.93,
                    operativity_fact=of_,
                    operativity_plan_pct=0.92,
                    independence_plan=0.9,
                    independence_fact=ind_f,
                    resolution_time_plan=4.0,
                    resolution_time_fact=3.2 + _u01(week_idx, f"rt{gi}") * 1.5,
                    wait_time_plan=0.5,
                    wait_time_fact=0.4 + _u01(week_idx, f"wt{gi}") * 0.3,
                )
            )
            session.add(
                ScoQualityExtended(
                    week_id=wid,
                    group_name=group,
                    opened=120 + gi * 15 + week_idx,
                    violated_ks=2 + gi,
                    completed=110 + gi * 14,
                    complaint=1 + (gi % 3),
                    returned=3 + gi,
                    bad=4 + gi,
                    good=40 + gi * 5,
                    excellent=60 + gi * 6,
                    thanks=5 + gi,
                    timeliness_fact=tf,
                    operativity_fact=of_,
                    independence_fact=ind_f,
                )
            )

        totals = {k: 0.0 for k in _WEEKLY_METRIC_KEYS}
        for dow in range(7):
            d = start + timedelta(days=dow)
            noise = _u01(week_idx, f"d{dow}")
            inp = base_flow * (0.92 + 0.16 * noise)

            robots = inp * (0.09 + 0.04 * _u01(week_idx, f"rb{dow}"))
            chatbots = inp * (0.06 + 0.03 * _u01(week_idx, f"cb{dow}"))
            self_r = inp * (0.28 + 0.08 * _u01(week_idx, f"sr{dow}"))
            digital = robots + chatbots + self_r

            asoz = digital * (0.45 + 0.1 * _u01(week_idx, f"az{dow}"))
            not_asoz = digital - asoz
            if not_asoz < 0:
                not_asoz = digital * 0.4
            asoz_d = asoz * (0.75 + 0.15 * _u01(week_idx, f"azd{dow}"))
            not_asoz_d = not_asoz * (0.65 + 0.2 * _u01(week_idx, f"nazd{dow}"))

            row = ScoDailyMetric(
                week_id=wid,
                date_str=format_daily_metric_date(d),
                input_flow=round(inp, 1),
                digital_services=round(digital, 1),
                robots=round(robots, 1),
                chatbots=round(chatbots, 1),
                asoz=round(asoz, 1),
                not_asoz=round(not_asoz, 1),
                asoz_digital=round(asoz_d, 1),
                not_asoz_digital=round(not_asoz_d, 1),
                self_resolved=round(self_r, 1),
            )
            session.add(row)
            totals["Входной поток (всего)"] += float(row.input_flow or 0)
            totals["Цифровые сервисы (всего)"] += float(row.digital_services or 0)
            totals["Роботы"] += float(row.robots or 0)
            totals["Чат-боты"] += float(row.chatbots or 0)
            totals["АС ОЗ"] += float(row.asoz or 0)
            totals["не АС ОЗ"] += float(row.not_asoz or 0)
            totals["Цифровые сервисы АС ОЗ"] += float(row.asoz_digital or 0)
            totals["Цифровые сервисы не АС ОЗ"] += float(row.not_asoz_digital or 0)
            totals["Самостоятельность"] += float(row.self_resolved or 0)

        for key, val in totals.items():
            session.add(ScoWeeklySummary(week_id=wid, metric_name=key, value=round(val, 2)))

        weeks_created += 1

    session.commit()
    return {
        "weeks": weeks_created,
        "groups": len(DEMO_GROUP_NAMES),
        "group_names": list(DEMO_GROUP_NAMES),
    }
