"""
@file: data_engine.py
@description: Парсинг и агрегация данных из Excel
@dependencies: polars, openpyxl, excel_parser
@created: 2025-03-17
"""

from datetime import date, datetime as dt
from pathlib import Path
from typing import Any

import openpyxl

from app.core.config import get_settings
from app.sco.utils.excel_parser import detect_file_type, read_sheet

_BACKEND_DIR = Path(__file__).resolve().parents[3]


def _data_in_path() -> Path:
    p = Path(get_settings().sco_data_dir)
    if not p.is_absolute():
        p = (_BACKEND_DIR / p).resolve()
    p.mkdir(parents=True, exist_ok=True)
    return p


def load_report(path: Path) -> dict[str, Any]:
    """
    Парсит report.xlsx — качественные KPI по рабочим группам.
    Колонки: Тип периода, Период, Ракурс, Рабочая группа, Всего обращений (Пр/п, Факт),
    Уровень качества, Своевременность, Оперативность, Самостоятельность, Время решения, Время ожидания.
    """
    rows = read_sheet(path)
    if len(rows) < 3:
        return {"groups": [], "period": None}

    header = rows[1]
    data_rows = [r for r in rows[2:] if r and any(c is not None for c in r)]

    groups = []
    period = None
    for row in data_rows:
        if len(row) < 5:
            continue
        period_val = row[1]
        group = row[3]
        if group and str(group).strip() and str(group) != "Рабочая группа":
            if period is None and period_val:
                period = str(period_val)
            groups.append({
                "group": str(group).strip(),
                "period": str(period_val) if period_val else None,
                "total_plan": row[4] if len(row) > 4 else None,
                "total_fact": row[5] if len(row) > 5 else None,
                "quality_fact": row[6] if len(row) > 6 else None,
                "quality_plan_pct": row[7] if len(row) > 7 else None,
                "timeliness_fact": row[8] if len(row) > 8 else None,
                "timeliness_plan_pct": row[9] if len(row) > 9 else None,
                "operativity_fact": row[10] if len(row) > 10 else None,
                "operativity_plan_pct": row[11] if len(row) > 11 else None,
                "independence_plan": row[12] if len(row) > 12 else None,
                "independence_fact": row[13] if len(row) > 13 else None,
                "independence_delta": row[14] if len(row) > 14 else None,
                "resolution_time_plan": row[15] if len(row) > 15 else None,
                "resolution_time_fact": row[16] if len(row) > 16 else None,
                "resolution_time_delta": row[17] if len(row) > 17 else None,
                "wait_time_plan": row[18] if len(row) > 18 else None,
                "wait_time_fact": row[19] if len(row) > 19 else None,
                "wait_time_delta": row[20] if len(row) > 20 else None,
            })

    return {"groups": groups, "period": period}


def load_report_extended(path: Path) -> dict[str, Any]:
    """Парсит report (1).xlsx — расширенный отчёт с оценками."""
    rows = read_sheet(path)
    if len(rows) < 3:
        return {"groups": [], "period": None}

    data_rows = [r for r in rows[2:] if r and any(c is not None for c in r)]
    groups = []
    period = None
    for row in data_rows:
        if len(row) < 5:
            continue
        group = row[3]
        if group and str(group).strip():
            if period is None and row[1]:
                period = str(row[1])
            groups.append({
                "group": str(group).strip(),
                "opened": row[4] if len(row) > 4 else None,
                "violated_ks": row[5] if len(row) > 5 else None,
                "completed": row[6] if len(row) > 6 else None,
                "complaint": row[7] if len(row) > 7 else None,
                "returned": row[8] if len(row) > 8 else None,
                "bad": row[9] if len(row) > 9 else None,
                "good": row[10] if len(row) > 10 else None,
                "excellent": row[11] if len(row) > 11 else None,
                "thanks": row[12] if len(row) > 12 else None,
                "timeliness_fact": row[15] if len(row) > 15 else None,
                "timeliness_violated": row[16] if len(row) > 16 else None,
                "operativity_fact": row[17] if len(row) > 17 else None,
                "operativity_violated": row[18] if len(row) > 18 else None,
                "independence_fact": row[19] if len(row) > 19 else None,
                "independence_violated": row[20] if len(row) > 20 else None,
            })

    return {"groups": groups, "period": period}


def load_weekly(path: Path) -> dict[str, Any]:
    """
    Парсит ЦС СЦО YYYY ДД.ММ-ДД.ММ.xlsx — ежедневная разбивка за неделю.
    Строки: Входной поток, Цифровые сервисы, Роботы, Чат-боты, АС ОЗ, не АС ОЗ, Самостоятельность, проценты.
    """
    rows = read_sheet(path)
    if len(rows) < 2:
        return {"daily": [], "weekly": {}, "dates": []}

    header = rows[0]
    dates = [c for c in header[1:] if c is not None and str(c).strip() and "—" not in str(c) and "." in str(c)]
    data_map = {}
    for row in rows[1:]:
        if not row:
            continue
        key = row[0]
        if key is None:
            continue
        key = str(key).strip()
        if not key or "—" in key:
            continue
        norm_key = METRIC_ROW_MAP.get(key, key)
        if norm_key.startswith("-"):
            norm_key = norm_key.lstrip("-").strip() or key
        values = row[1 : 1 + len(dates)] if dates else []
        data_map[norm_key] = values

    daily = []
    for i, d in enumerate(dates):
        day_data = {"date": str(d)}
        for k, vals in data_map.items():
            if i < len(vals) and vals[i] is not None:
                try:
                    day_data[k] = float(vals[i])
                except (TypeError, ValueError):
                    day_data[k] = vals[i]
        daily.append(day_data)

    weekly = {}
    in_weekly_section = False
    for row in rows:
        if not row or len(row) < 2:
            continue
        c1 = str(row[1]).strip() if len(row) > 1 and row[1] else ""
        if "03-15" in c1 or "03-16" in c1 or "04-" in c1 or "—" in c1:
            in_weekly_section = True
            continue
        c0 = str(row[0]).strip() if row[0] else ""
        if in_weekly_section and c0:
            val = row[1]
            if val is not None:
                try:
                    weekly[c0] = float(val)
                except (TypeError, ValueError):
                    weekly[c0] = val

    return {"daily": daily, "weekly": weekly, "dates": dates}


MONTH_SHEETS = ["Январь", "Февраль", "Март", "Апрель", "Май", "Июнь", "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь"]
METRIC_ROW_MAP = {
    "Входной поток (всего)": "Входной поток (всего)",
    "Цифровые сервисы (всего)": "Цифровые сервисы (всего)",
    "-Роботы": "Роботы",
    "-Чат-боты": "Чат-боты",
    "Входной поток АС ОЗ": "АС ОЗ",
    "Входной поток не АС ОЗ": "не АС ОЗ",
}


def load_annual_report(path: Path) -> dict[str, Any]:
    """
    Парсит «Отчёт ЦС СЦО за YYYY год.xlsx».
    Возвращает {"weeks": [{"start_date": date, "daily": [...], "weekly": {...}}, ...]}.
    """
    from collections import defaultdict

    result_weeks: list[dict] = []
    wb = openpyxl.load_workbook(path, data_only=True)

    for sheet_name in MONTH_SHEETS:
        if sheet_name not in wb.sheetnames:
            continue
        ws = wb[sheet_name]
        rows = [[c.value for c in row] for row in ws.iter_rows()]

        if len(rows) < 2:
            continue
        header = rows[0]
        dates = []
        for c in header[2:]:
            if c is None:
                break
            if isinstance(c, dt):
                dates.append(c.date())
            elif isinstance(c, date):
                dates.append(c)
            else:
                break

        if not dates:
            continue

        data_map = {}
        for row in rows[1:]:
            if not row or row[0] is None:
                continue
            key = str(row[0]).strip()
            if key in METRIC_ROW_MAP:
                data_map[METRIC_ROW_MAP[key]] = [row[i] if i < len(row) else None for i in range(2, 2 + len(dates))]
            elif key in ("Входной поток (всего)", "Цифровые сервисы (всего)", "Самостоятельность"):
                data_map[key] = [row[i] if i < len(row) else None for i in range(2, 2 + len(dates))]

        daily_by_date = defaultdict(dict)
        for i, d in enumerate(dates):
            daily_by_date[d]["date"] = str(d)
            for k, vals in data_map.items():
                if i < len(vals) and vals[i] is not None:
                    try:
                        daily_by_date[d][k] = float(vals[i])
                    except (TypeError, ValueError):
                        daily_by_date[d][k] = vals[i]

        daily_list = [daily_by_date[d] for d in sorted(daily_by_date.keys())]

        by_week: dict[tuple[int, int], list] = defaultdict(list)
        for day_data in daily_list:
            d_val = day_data.get("date", "")
            try:
                if isinstance(d_val, date):
                    d = d_val
                else:
                    d = dt.strptime(str(d_val)[:10], "%Y-%m-%d").date()
            except (ValueError, TypeError):
                continue
            y, w, _ = d.isocalendar()
            by_week[(y, w)].append(day_data)

        for (y, w), day_list in sorted(by_week.items()):
            if not day_list:
                continue
            start_d = date.fromisocalendar(y, w, 1)
            total_flow = sum(
                float(d.get("Входной поток (всего)") or d.get("Входной поток") or 0)
                for d in day_list
            )
            total_digital = sum(
                float(d.get("Цифровые сервисы (всего)") or d.get("Цифровые сервисы") or 0)
                for d in day_list
            )
            weekly = {
                "Входной поток (всего)": total_flow,
                "Цифровые сервисы (всего)": total_digital,
                "Процент цифровых сервисов": total_digital / total_flow if total_flow else 0,
            }
            for k in ("Роботы", "Чат-боты", "АС ОЗ", "не АС ОЗ", "Самостоятельность"):
                s = sum(float(d[k]) for d in day_list if d.get(k) is not None)
                if s:
                    weekly[k] = s
            result_weeks.append({
                "start_date": start_d,
                "daily": day_list,
                "weekly": weekly,
            })

    wb.close()
    return {"weeks": result_weeks}


def load_data_from_doc() -> dict[str, Any]:
    """Загружает данные из папки Doc (report.xlsx, report (1).xlsx, ЦС СЦО файлы)."""
    doc = _data_in_path()
    if not doc.exists():
        return {"quality": {}, "quality_ext": {}, "weekly": {}, "files": []}

    result = {"quality": {}, "quality_ext": {}, "weekly": {}, "files": []}

    for f in doc.glob("*.xlsx"):
        if f.name.startswith("~"):
            continue
        ftype = detect_file_type(f.name)
        try:
            if ftype == "report":
                result["quality"] = load_report(f)
                result["files"].append({"name": f.name, "type": "report"})
            elif ftype == "report_extended":
                result["quality_ext"] = load_report_extended(f)
                result["files"].append({"name": f.name, "type": "report_extended"})
            elif ftype == "weekly":
                result["weekly"] = load_weekly(f)
                result["files"].append({"name": f.name, "type": "weekly"})
        except Exception as e:
            import logging
            logging.getLogger(__name__).warning("Failed to load %s: %s", f.name, e)

    return result
