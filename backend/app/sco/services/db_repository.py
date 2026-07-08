"""
@file: db_repository.py
@description: Чтение данных из БД для API дашборда
@dependencies: database, kpi_calculator
@created: 2025-03-17
"""

from collections import defaultdict
from datetime import date, timedelta
from typing import Any

from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.sco.models import (
    ScoDailyMetric,
    ScoQualityExtended,
    ScoQualityKpi,
    ScoWeekPeriod,
    ScoWeeklySummary,
)
from app.sco.services.group_registry import get_enabled_groups
from app.sco.services.kpi_calculator import compute_overview, enrich_quality_data
from app.sco.services.settings_loader import get_quality_dashboard_groups
from app.sco.utils.date_utils import format_daily_metric_date, parse_daily_metric_date


def get_session():
    return SessionLocal()


def _dashboard_group_name_allowed(name: str) -> bool:
    """
    Учитывается ли строка KPI/Extended для дашбордов и трендов (как в legacy SCO).
    - Задан quality_dashboard_groups — только точные имена из списка.
    - Иначе если в реестре есть включённые группы — только они.
    - Иначе (реестр пуст или все выключены) — все имена из данных.
    """
    if not name or not str(name).strip():
        return False
    name = str(name).strip()
    allowlist = get_quality_dashboard_groups()
    if allowlist:
        return name in set(allowlist)
    enabled = get_enabled_groups()
    if enabled:
        return name in enabled
    return True


def _filter_kpi_rows_for_dashboard(rows: list) -> list:
    return [r for r in rows if _dashboard_group_name_allowed(r.group_name)]


def _filter_ext_rows_for_dashboard(rows: list) -> list:
    return [r for r in rows if _dashboard_group_name_allowed(r.group_name)]


def _apply_quality_group_filters(groups: list[dict]) -> list[dict]:
    """Фильтр и порядок строк для API качества (см. _dashboard_group_name_allowed)."""
    if not groups:
        return []
    out = [g for g in groups if _dashboard_group_name_allowed(str(g.get("group", "")))]
    allowlist = get_quality_dashboard_groups()
    if allowlist:
        by_name = {g["group"]: g for g in out if g.get("group")}
        return [by_name[n] for n in allowlist if n in by_name]
    out.sort(key=lambda x: str(x.get("group", "")))
    return out


def week_period_display_label(start_date: date) -> str:
    """Подпись недели для UI/API: понедельник в формате ДД.ММ.ГГГГ."""
    return start_date.strftime("%d.%m.%Y")


def normalize_sco_week_period_labels(session: Session) -> int:
    """
    Приводит sco_week_periods.label к формату ДД.ММ.ГГГГ (понедельник).
    Идемпотентно; для миграции с прежнего ISO-вида YYYY-Www.
    """
    try:
        rows = session.query(ScoWeekPeriod).all()
    except Exception:
        session.rollback()
        return 0
    updated = 0
    for wp in rows:
        expected = week_period_display_label(wp.start_date)
        if wp.label != expected:
            wp.label = expected
            updated += 1
    if updated:
        session.commit()
    return updated


def ensure_week_period(session: Session, start_date: date) -> ScoWeekPeriod:
    """Создаёт или возвращает ScoWeekPeriod для данной недели."""
    end_date = start_date + timedelta(days=6)
    label = week_period_display_label(start_date)

    existing = session.query(ScoWeekPeriod).filter_by(start_date=start_date).first()
    if existing:
        if existing.label != label:
            existing.label = label
            session.flush()
        return existing

    wp = ScoWeekPeriod(start_date=start_date, end_date=end_date, label=label)
    session.add(wp)
    session.flush()
    return wp


def get_latest_week_id(session: Session) -> int | None:
    """Возвращает ID последней недели с ненулевым потоком, иначе — последней с любыми данными, иначе — по дате."""
    ids_with_flow = {
        r[0] for r in
        session.query(ScoWeeklySummary.week_id)
        .filter(
            ScoWeeklySummary.metric_name == "Входной поток (всего)",
            ScoWeeklySummary.value > 0,
        )
        .distinct()
        .all()
    }
    if ids_with_flow:
        wp = (
            session.query(ScoWeekPeriod)
            .filter(ScoWeekPeriod.id.in_(ids_with_flow))
            .order_by(ScoWeekPeriod.start_date.desc())
            .first()
        )
        return wp.id if wp else None
    ids_ws = {r[0] for r in session.query(ScoWeeklySummary.week_id).distinct().all()}
    ids_dm = {r[0] for r in session.query(ScoDailyMetric.week_id).distinct().all()}
    ids_with_data = ids_ws | ids_dm
    if ids_with_data:
        wp = (
            session.query(ScoWeekPeriod)
            .filter(ScoWeekPeriod.id.in_(ids_with_data))
            .order_by(ScoWeekPeriod.start_date.desc())
            .first()
        )
        return wp.id if wp else None
    wp = session.query(ScoWeekPeriod).order_by(ScoWeekPeriod.start_date.desc()).first()
    return wp.id if wp else None


def _zero_daily_row(d: date) -> dict[str, Any]:
    """Пустая строка дневных метрик (выходной / нет выгрузки)."""
    return {
        "date": format_daily_metric_date(d),
        "Входной поток (всего)": 0.0,
        "Цифровые сервисы (всего)": 0.0,
        "Роботы": 0.0,
        "Чат-боты": 0.0,
        "АС ОЗ": 0.0,
        "не АС ОЗ": 0.0,
        "Цифровые сервисы АС ОЗ": 0.0,
        "Цифровые сервисы не АС ОЗ": 0.0,
        "Самостоятельность": 0.0,
    }


def _resolve_display_date_range(
    session: Session, period: str | None, week_ids: list[int]
) -> tuple[date, date] | None:
    """
    Календарные границы отображения дневных данных: полная неделя / месяц / квартал.
    """
    if not week_ids:
        return None
    if period and period.startswith("month:"):
        try:
            part = period.split(":")[1]
            y, m = int(part[:4]), int(part[5:7])
            from calendar import monthrange

            _, last_d = monthrange(y, m)
            return (date(y, m, 1), date(y, m, last_d))
        except (ValueError, IndexError):
            pass
    if period and period.startswith("quarter:"):
        try:
            part = period.split(":")[1]
            y = int(part[:4])
            q = int(part.split("-Q")[1])
            start_m = (q - 1) * 3 + 1
            end_m = q * 3
            from calendar import monthrange

            _, last_d = monthrange(y, end_m)
            return (date(y, start_m, 1), date(y, end_m, last_d))
        except (ValueError, IndexError):
            pass
    if period and period.startswith("year:"):
        try:
            y = int(period.split(":")[1])
            return (date(y, 1, 1), date(y, 12, 31))
        except (ValueError, IndexError):
            pass
    wps = (
        session.query(ScoWeekPeriod)
        .filter(ScoWeekPeriod.id.in_(week_ids))
        .order_by(ScoWeekPeriod.start_date)
        .all()
    )
    if not wps:
        return None
    return (wps[0].start_date, wps[-1].end_date)


def _fill_daily_calendar_gaps(
    daily: list[dict[str, Any]],
    range_start: date,
    range_end: date,
) -> list[dict[str, Any]]:
    """Все календарные дни в диапазоне; отсутствующие в БД — нули (сб/вс и т.д.)."""
    if range_start > range_end:
        return daily
    default_year = range_start.year
    by_d: dict[date, dict[str, Any]] = {}
    for row in daily:
        raw = row.get("date")
        if raw is None:
            continue
        pd = parse_daily_metric_date(str(raw), default_year)
        if pd is None and range_end.year != default_year:
            pd = parse_daily_metric_date(str(raw), range_end.year)
        if pd is None:
            continue
        r = dict(row)
        r["date"] = format_daily_metric_date(pd)
        by_d[pd] = r
    out: list[dict[str, Any]] = []
    cur = range_start
    while cur <= range_end:
        if cur in by_d:
            out.append(by_d[cur])
        else:
            out.append(_zero_daily_row(cur))
        cur += timedelta(days=1)
    return out


def _resolve_period_to_week_ids(session: Session, period: str | None) -> tuple[list[int] | None, str | None]:
    """
    period: "week:1" | "month:2025-01" | "quarter:2025-Q1" | "year:2025"
    Возвращает (week_ids, period_label).
    """
    if not period:
        wid = get_latest_week_id(session)
        if wid:
            wp = session.query(ScoWeekPeriod).get(wid)
            return ([wid], str(wp.start_date) if wp else None)
        return (None, None)
    if period.startswith("week:"):
        try:
            wid = int(period.split(":")[1])
            wp = session.query(ScoWeekPeriod).get(wid)
            return ([wid], str(wp.start_date) if wp else None)
        except (ValueError, IndexError):
            return (None, None)
    if period.startswith("month:"):
        try:
            part = period.split(":")[1]
            y, m = int(part[:4]), int(part[5:7])
            from calendar import monthrange
            _, last_d = monthrange(y, m)
            start_d = date(y, m, 1)
            end_d = date(y, m, last_d)
            wps = (
                session.query(ScoWeekPeriod)
                .filter(ScoWeekPeriod.start_date <= end_d, ScoWeekPeriod.end_date >= start_d)
                .order_by(ScoWeekPeriod.start_date)
                .all()
            )
            if not wps:
                return (None, None)
            return ([w.id for w in wps], f"{y}-{m:02d}")
        except (ValueError, IndexError):
            return (None, None)
    if period.startswith("quarter:"):
        try:
            part = period.split(":")[1]
            y = int(part[:4])
            q = int(part.split("-Q")[1])
            start_m = (q - 1) * 3 + 1
            end_m = q * 3
            from calendar import monthrange
            _, last_d = monthrange(y, end_m)
            start_d = date(y, start_m, 1)
            end_d = date(y, end_m, last_d)
            wps = (
                session.query(ScoWeekPeriod)
                .filter(ScoWeekPeriod.start_date >= start_d, ScoWeekPeriod.start_date <= end_d)
                .order_by(ScoWeekPeriod.start_date)
                .all()
            )
            if not wps:
                return (None, None)
            return ([w.id for w in wps], f"{y}-Q{q}")
        except (ValueError, IndexError):
            return (None, None)
    if period.startswith("year:"):
        try:
            y = int(period.split(":")[1])
            start_d = date(y, 1, 1)
            end_d = date(y, 12, 31)
            wps = (
                session.query(ScoWeekPeriod)
                .filter(ScoWeekPeriod.start_date >= start_d, ScoWeekPeriod.start_date <= end_d)
                .order_by(ScoWeekPeriod.start_date)
                .all()
            )
            if not wps:
                return (None, None)
            return ([w.id for w in wps], str(y))
        except (ValueError, IndexError):
            return (None, None)
    return (None, None)


def _agg_summaries(session: Session, week_ids: list[int]) -> dict[str, float]:
    """Суммирует ScoWeeklySummary по нескольким неделям. Проценты пересчитываются."""
    sum_keys = {
        "Входной поток (всего)", "Цифровые сервисы (всего)", "Роботы", "Чат-боты",
        "АС ОЗ", "не АС ОЗ", "Цифровые сервисы АС ОЗ", "Цифровые сервисы не АС ОЗ", "Самостоятельность",
    }
    skip_keys = {"Процент цифровых сервисов", "Процент роботов", "Процент чат-ботов", "Процент АС ОЗ", "Процент не АС ОЗ", "Процент самостоятельности"}
    result: dict[str, float] = {}
    if not week_ids:
        return result
    rows = session.query(ScoWeeklySummary).filter(ScoWeeklySummary.week_id.in_(week_ids)).all()
    for s in rows:
        if not s.metric_name or s.value is None:
            continue
        v = float(s.value)
        if s.metric_name in skip_keys:
            continue
        result[s.metric_name] = result.get(s.metric_name, 0) + v
    flow = result.get("Входной поток (всего)", 0) or 0
    digital = result.get("Цифровые сервисы (всего)", 0) or 0
    robots = result.get("Роботы", 0) or 0
    chatbots = result.get("Чат-боты", 0) or 0
    asoz = result.get("АС ОЗ", 0) or 0
    not_asoz = result.get("не АС ОЗ", 0) or 0
    asoz_digital = result.get("Цифровые сервисы АС ОЗ", 0) or 0
    not_asoz_digital = result.get("Цифровые сервисы не АС ОЗ", 0) or 0
    self_resolved = result.get("Самостоятельность", 0) or 0

    if flow > 0:
        result["Процент цифровых сервисов"] = digital / flow
        result["Процент роботов"] = robots / flow
        result["Процент чат-ботов"] = chatbots / flow
    if asoz > 0:
        result["Процент АС ОЗ"] = asoz_digital / asoz
    if not_asoz > 0:
        result["Процент не АС ОЗ"] = not_asoz_digital / not_asoz
    if flow > 0:
        result["Процент самостоятельности"] = self_resolved / flow
    return result


def _agg_quality_kpi(session: Session, week_ids: list[int]) -> list[dict]:
    """Агрегирует ScoQualityKpi по группам (суммы для числовых, средние для долей)."""
    by_group: dict[str, list[dict]] = defaultdict(list)
    if not week_ids:
        return []
    rows = session.query(ScoQualityKpi).filter(ScoQualityKpi.week_id.in_(week_ids)).all()
    for g in rows:
        by_group[g.group_name].append({
                "total_plan": g.total_plan, "total_fact": g.total_fact,
                "quality_fact": g.quality_fact, "timeliness_fact": g.timeliness_fact,
                "operativity_fact": g.operativity_fact, "independence_fact": g.independence_fact,
                "resolution_time_fact": g.resolution_time_fact,
            })
    out = []
    for group_name, rows in by_group.items():
        n = len(rows)
        total_plan = sum(r["total_plan"] or 0 for r in rows)
        total_fact = sum(r["total_fact"] or 0 for r in rows)
        q_vals = [r["quality_fact"] for r in rows if r["quality_fact"] is not None]
        t_vals = [r["timeliness_fact"] for r in rows if r["timeliness_fact"] is not None]
        o_vals = [r["operativity_fact"] for r in rows if r["operativity_fact"] is not None]
        i_vals = [r["independence_fact"] for r in rows if r["independence_fact"] is not None]
        rt_vals = [r["resolution_time_fact"] for r in rows if r["resolution_time_fact"] is not None]
        out.append({
            "group": group_name,
            "total_plan": total_plan or None,
            "total_fact": total_fact or None,
            "quality_fact": (sum(q_vals) / len(q_vals)) if q_vals else None,
            "timeliness_fact": (sum(t_vals) / len(t_vals)) if t_vals else None,
            "operativity_fact": (sum(o_vals) / len(o_vals)) if o_vals else None,
            "independence_fact": (sum(i_vals) / len(i_vals)) if i_vals else None,
            "resolution_time_fact": (sum(rt_vals) / len(rt_vals)) if rt_vals else None,
        })
    return _apply_quality_group_filters(out)


def get_overview_data(session: Session, week_id: int | None = None, period: str | None = None) -> dict[str, Any]:
    """Сводные метрики для главного экрана. period: week:1 | month:2025-01 | quarter:2025-Q1"""
    week_ids, period_label = _resolve_period_to_week_ids(session, period or (f"week:{week_id}" if week_id else None))
    if not week_ids:
        return {"metrics": {}, "period": None}

    summaries = _agg_summaries(session, week_ids)
    groups_raw = _agg_quality_kpi(session, week_ids)

    quality = {
        "groups": [
            {
                "group": g["group"],
                "total_plan": g["total_plan"],
                "total_fact": g["total_fact"],
                "quality_fact": g["quality_fact"],
                "timeliness_fact": g["timeliness_fact"],
                "operativity_fact": g["operativity_fact"],
                "independence_fact": g["independence_fact"],
                "resolution_time_fact": g["resolution_time_fact"],
            }
            for g in groups_raw
        ],
        "period": period_label,
    }

    weekly = {"weekly": summaries}
    metrics = compute_overview(quality, weekly)
    return {"metrics": metrics, "period": period_label}


def _agg_quality_kpi_full(session: Session, week_ids: list[int]) -> list[dict]:
    """Полная агрегация ScoQualityKpi для таблицы качества."""
    by_group: dict[str, list] = defaultdict(list)
    if not week_ids:
        return []
    rows = session.query(ScoQualityKpi).filter(ScoQualityKpi.week_id.in_(week_ids)).all()
    for g in rows:
        by_group[g.group_name].append(g)
    out = []
    for group_name, rows in by_group.items():
        n = len(rows)
        out.append({
            "group": group_name,
            "total_plan": sum(r.total_plan or 0 for r in rows) or None,
            "total_fact": sum(r.total_fact or 0 for r in rows) or None,
            "quality_fact": _avg([r.quality_fact for r in rows]),
            "quality_plan_pct": _avg([r.quality_plan_pct for r in rows]),
            "timeliness_fact": _avg([r.timeliness_fact for r in rows]),
            "timeliness_plan_pct": _avg([r.timeliness_plan_pct for r in rows]),
            "operativity_fact": _avg([r.operativity_fact for r in rows]),
            "operativity_plan_pct": _avg([r.operativity_plan_pct for r in rows]),
            "independence_plan": _avg([r.independence_plan for r in rows]),
            "independence_fact": _avg([r.independence_fact for r in rows]),
            "resolution_time_plan": _avg([r.resolution_time_plan for r in rows]),
            "resolution_time_fact": _avg([r.resolution_time_fact for r in rows]),
            "wait_time_plan": _avg([r.wait_time_plan for r in rows]),
            "wait_time_fact": _avg([r.wait_time_fact for r in rows]),
        })
    return _apply_quality_group_filters(out)


def _avg(vals: list) -> float | None:
    v = [x for x in vals if x is not None]
    return (sum(v) / len(v)) if v else None


def get_quality_data(session: Session, week_id: int | None = None, period: str | None = None) -> dict[str, Any]:
    """Качественные показатели по рабочим группам."""
    week_ids, period_label = _resolve_period_to_week_ids(session, period or (f"week:{week_id}" if week_id else None))
    if not week_ids:
        return {"groups": [], "period": None}

    groups = _agg_quality_kpi_full(session, week_ids)
    enriched = enrich_quality_data(groups)
    return {"groups": enriched, "period": period_label}


def get_quantity_data(session: Session, week_id: int | None = None, period: str | None = None) -> dict[str, Any]:
    """Количественные показатели. Для месяца/квартала — агрегация weekly, daily объединяется."""
    period_resolved = period or (f"week:{week_id}" if week_id else None)
    week_ids, period_label = _resolve_period_to_week_ids(session, period_resolved)
    if not week_ids:
        return {"daily": [], "weekly": {}, "dates": []}

    daily = []
    rows = session.query(ScoDailyMetric).filter(ScoDailyMetric.week_id.in_(week_ids)).order_by(ScoDailyMetric.date_str).all()
    for d in rows:
        daily.append({
                "date": d.date_str,
                "Входной поток (всего)": d.input_flow,
                "Цифровые сервисы (всего)": d.digital_services,
                "Роботы": d.robots,
                "Чат-боты": d.chatbots,
                "АС ОЗ": d.asoz,
                "не АС ОЗ": d.not_asoz,
                "Цифровые сервисы АС ОЗ": d.asoz_digital,
                "Цифровые сервисы не АС ОЗ": d.not_asoz_digital,
                "Самостоятельность": d.self_resolved,
            })
    dr = _resolve_display_date_range(session, period_resolved, week_ids)
    if dr:
        daily = _fill_daily_calendar_gaps(daily, dr[0], dr[1])
    dates = [d["date"] for d in daily]
    weekly = _agg_summaries(session, week_ids)

    return {"daily": daily, "weekly": weekly, "dates": dates, "period_label": period_label}


def _pct_from_weekly(w: dict, key: str, abs_key: str, denom_key: str) -> float | None:
    """Вычисляет процент из weekly: abs_key/denom_key."""
    val = w.get(key)
    if val is not None:
        try:
            return float(val)
        except (TypeError, ValueError):
            pass
    denom = float(w.get(denom_key) or 0)
    abs_val = float(w.get(abs_key) or 0)
    return (abs_val / denom) if denom > 0 else None


def get_digital_services_data(session: Session, week_id: int | None = None, period: str | None = None) -> dict[str, Any]:
    """Показатели цифровых сервисов. Проценты вычисляются из абсолютных значений."""
    q = get_quantity_data(session, week_id, period)
    w = q.get("weekly", {}) or {}
    flow = float(w.get("Входной поток (всего)") or w.get("Входной поток") or 0)

    digital_pct = _pct_from_weekly(w, "Процент цифровых сервисов", "Цифровые сервисы (всего)", "Входной поток (всего)")
    robots_pct = _pct_from_weekly(w, "Процент роботов", "Роботы", "Входной поток (всего)")
    chatbots_pct = _pct_from_weekly(w, "Процент чат-ботов", "Чат-боты", "Входной поток (всего)")
    asoz_pct = _pct_from_weekly(w, "Процент АС ОЗ", "Цифровые сервисы АС ОЗ", "АС ОЗ")
    not_asoz_pct = _pct_from_weekly(w, "Процент не АС ОЗ", "Цифровые сервисы не АС ОЗ", "не АС ОЗ")
    independence_pct = _pct_from_weekly(w, "Процент самостоятельности", "Самостоятельность", "Входной поток (всего)")

    daily_raw = q.get("daily", [])
    daily = []
    for d in daily_raw:
        row = dict(d)
        fl = float(d.get("Входной поток (всего)") or 0)
        dg = float(d.get("Цифровые сервисы (всего)") or 0)
        rb = float(d.get("Роботы") or 0)
        cb = float(d.get("Чат-боты") or 0)
        az = float(d.get("АС ОЗ") or 0)
        naz = float(d.get("не АС ОЗ") or 0)
        az_dg = float(d.get("Цифровые сервисы АС ОЗ") or 0)
        naz_dg = float(d.get("Цифровые сервисы не АС ОЗ") or 0)
        slf = float(d.get("Самостоятельность") or 0)
        row["digital_pct"] = (dg / fl * 100) if fl > 0 else None
        row["robots_pct"] = (rb / fl * 100) if fl > 0 else None
        row["chatbots_pct"] = (cb / fl * 100) if fl > 0 else None
        row["asoz_pct"] = (az_dg / az * 100) if az > 0 else None
        row["not_asoz_pct"] = (naz_dg / naz * 100) if naz > 0 else None
        row["independence_pct"] = (slf / fl * 100) if fl > 0 else None
        daily.append(row)

    return {
        "robots_pct": robots_pct,
        "chatbots_pct": chatbots_pct,
        "digital_pct": digital_pct,
        "asoz_pct": asoz_pct,
        "not_asoz_pct": not_asoz_pct,
        "independence_pct": independence_pct,
        "daily": daily,
    }


def get_quality_extended_data(session: Session, week_id: int | None = None, period: str | None = None) -> dict[str, Any]:
    """Расширенные качественные показатели (оценки, жалобы, возвраты)."""
    week_ids, period_label = _resolve_period_to_week_ids(session, period or (f"week:{week_id}" if week_id else None))
    if not week_ids:
        return {"groups": [], "period": None}

    by_group: dict[str, list] = defaultdict(list)
    if not week_ids:
        return {"groups": [], "period": None}
    rows = session.query(ScoQualityExtended).filter(ScoQualityExtended.week_id.in_(week_ids)).all()
    for g in rows:
        by_group[g.group_name].append(g)
    groups = []
    for group_name, rows in by_group.items():
        groups.append({
            "group": group_name,
            "opened": sum(r.opened or 0 for r in rows) or None,
            "violated_ks": sum(r.violated_ks or 0 for r in rows) or None,
            "completed": sum(r.completed or 0 for r in rows) or None,
            "complaint": sum(r.complaint or 0 for r in rows) or None,
            "returned": sum(r.returned or 0 for r in rows) or None,
            "bad": sum(r.bad or 0 for r in rows) or None,
            "good": sum(r.good or 0 for r in rows) or None,
            "excellent": sum(r.excellent or 0 for r in rows) or None,
            "thanks": sum(r.thanks or 0 for r in rows) or None,
            "timeliness_fact": _avg([r.timeliness_fact for r in rows]),
            "operativity_fact": _avg([r.operativity_fact for r in rows]),
            "independence_fact": _avg([r.independence_fact for r in rows]),
        })
    return {"groups": _apply_quality_group_filters(groups), "period": period_label}


def get_data_for_llm_context(session: Session, week_id: int | None = None, period: str | None = None) -> dict[str, Any]:
    """Данные в формате, совместимом с load_data_from_doc, для LLM контекста."""
    period_str = period or (f"week:{week_id}" if week_id else None)
    week_ids, period_label = _resolve_period_to_week_ids(session, period_str)
    if not week_ids:
        return {"quality": {}, "quality_ext": {}, "weekly": {}, "files": []}

    quality_data = get_quality_data(session, period=period_str)
    quality_ext_data = get_quality_extended_data(session, period=period_str)
    quantity_data = get_quantity_data(session, period=period_str)

    quality = {"groups": quality_data.get("groups", []), "period": period_label}
    quality_ext = {"groups": quality_ext_data.get("groups", []), "period": period_label}
    weekly = {
        "daily": quantity_data.get("daily", []),
        "weekly": quantity_data.get("weekly", {}),
        "dates": quantity_data.get("dates", []),
    }
    return {"quality": quality, "quality_ext": quality_ext, "weekly": weekly, "files": []}


def get_trends_data(
    session: Session,
    metric: str,
    weeks: int = 12,
    period: str | None = None,
) -> dict[str, Any]:
    """
    Данные по метрике за N недель для графиков трендов.
    Если period задан — недели вокруг выбранного периода; иначе — последние N недель.
    Поддерживаемые metric:
      total_flow, automation_pct, quality_level_pct, avg_resolution_time_hours,
      timeliness_pct, operativity_pct, independence_pct,
      complaints, returns, excellent_count, good_count, bad_count
    """
    if period:
        week_ids, _ = _resolve_period_to_week_ids(session, period)
        if week_ids:
            period_list = (
                session.query(ScoWeekPeriod)
                .filter(ScoWeekPeriod.id.in_(week_ids))
                .order_by(ScoWeekPeriod.start_date.asc())
                .all()
            )
            if len(period_list) > weeks:
                period_list = period_list[-weeks:]
        else:
            period_list = []
    else:
        period_list = (
            session.query(ScoWeekPeriod)
            .order_by(ScoWeekPeriod.start_date.desc())
            .limit(weeks)
            .all()
        )
        period_list = list(reversed(period_list))

    def _ws_val(wid: int, metric_name: str) -> float | None:
        s = session.query(ScoWeeklySummary).filter_by(week_id=wid, metric_name=metric_name).first()
        return float(s.value) if s and s.value is not None else None

    def _ws_pct(wid: int, pct_name: str, num_name: str, denom_name: str) -> float | None:
        """Возвращает процент 0–100. Сначала ищет сохранённый pct_name (0–1), иначе считает num/denom."""
        v = _ws_val(wid, pct_name)
        if v is not None:
            return v * 100
        denom = _ws_val(wid, denom_name)
        num = _ws_val(wid, num_name)
        if denom and denom > 0 and num is not None:
            return (num / denom) * 100
        return None

    result = []
    for wp in period_list:
        row = {"week_id": wp.id, "label": wp.label, "start_date": wp.start_date.isoformat()}

        if metric == "total_flow":
            row["value"] = _ws_val(wp.id, "Входной поток (всего)")

        elif metric in ("automation_pct", "digital_pct"):
            row["value"] = _ws_pct(wp.id, "Процент цифровых сервисов", "Цифровые сервисы (всего)", "Входной поток (всего)")

        elif metric == "robots_pct":
            row["value"] = _ws_pct(wp.id, "Процент роботов", "Роботы", "Входной поток (всего)")

        elif metric == "chatbots_pct":
            row["value"] = _ws_pct(wp.id, "Процент чат-ботов", "Чат-боты", "Входной поток (всего)")

        elif metric == "asoz_pct":
            row["value"] = _ws_pct(wp.id, "Процент АС ОЗ", "Цифровые сервисы АС ОЗ", "АС ОЗ")

        elif metric == "not_asoz_pct":
            row["value"] = _ws_pct(wp.id, "Процент не АС ОЗ", "Цифровые сервисы не АС ОЗ", "не АС ОЗ")

        elif metric == "self_pct":
            row["value"] = _ws_pct(wp.id, "Процент самостоятельности", "Самостоятельность", "Входной поток (всего)")

        elif metric == "quality_level_pct":
            kpis = _filter_kpi_rows_for_dashboard(session.query(ScoQualityKpi).filter_by(week_id=wp.id).all())
            vals = [g.quality_fact for g in kpis if g.quality_fact is not None]
            row["value"] = (sum(vals) / len(vals) * 100) if vals else None

        elif metric == "avg_resolution_time_hours":
            kpis = _filter_kpi_rows_for_dashboard(session.query(ScoQualityKpi).filter_by(week_id=wp.id).all())
            vals = [g.resolution_time_fact for g in kpis if g.resolution_time_fact is not None]
            row["value"] = (sum(vals) / len(vals)) if vals else None

        elif metric == "timeliness_pct":
            kpis = _filter_kpi_rows_for_dashboard(session.query(ScoQualityKpi).filter_by(week_id=wp.id).all())
            vals = [g.timeliness_fact for g in kpis if g.timeliness_fact is not None]
            row["value"] = (sum(vals) / len(vals) * 100) if vals else None

        elif metric == "operativity_pct":
            kpis = _filter_kpi_rows_for_dashboard(session.query(ScoQualityKpi).filter_by(week_id=wp.id).all())
            vals = [g.operativity_fact for g in kpis if g.operativity_fact is not None]
            row["value"] = (sum(vals) / len(vals) * 100) if vals else None

        elif metric == "independence_pct":
            kpis = _filter_kpi_rows_for_dashboard(session.query(ScoQualityKpi).filter_by(week_id=wp.id).all())
            vals = [g.independence_fact for g in kpis if g.independence_fact is not None]
            row["value"] = (sum(vals) / len(vals) * 100) if vals else None

        elif metric == "complaints":
            exts = _filter_ext_rows_for_dashboard(session.query(ScoQualityExtended).filter_by(week_id=wp.id).all())
            vals = [e.complaint for e in exts if e.complaint is not None]
            row["value"] = sum(vals) if vals else None

        elif metric == "returns":
            exts = _filter_ext_rows_for_dashboard(session.query(ScoQualityExtended).filter_by(week_id=wp.id).all())
            vals = [e.returned for e in exts if e.returned is not None]
            row["value"] = sum(vals) if vals else None

        elif metric == "excellent_count":
            exts = _filter_ext_rows_for_dashboard(session.query(ScoQualityExtended).filter_by(week_id=wp.id).all())
            vals = [e.excellent for e in exts if e.excellent is not None]
            row["value"] = sum(vals) if vals else None

        elif metric == "good_count":
            exts = _filter_ext_rows_for_dashboard(session.query(ScoQualityExtended).filter_by(week_id=wp.id).all())
            vals = [e.good for e in exts if e.good is not None]
            row["value"] = sum(vals) if vals else None

        elif metric == "bad_count":
            exts = _filter_ext_rows_for_dashboard(session.query(ScoQualityExtended).filter_by(week_id=wp.id).all())
            vals = [e.bad for e in exts if e.bad is not None]
            row["value"] = sum(vals) if vals else None

        else:
            row["value"] = None

        result.append(row)
    return {"metric": metric, "data": result}
