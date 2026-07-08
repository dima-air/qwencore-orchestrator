"""
@file: importer.py
@description: Импорт Excel из Doc/In/ в SQLite
@dependencies: data_engine, database, excel_parser
@created: 2025-03-17
"""

import re
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.sco.models import ScoDailyMetric, ScoQualityExtended, ScoQualityKpi, ScoWeekPeriod, ScoWeeklySummary
from app.sco.services.data_engine import load_annual_report, load_report, load_report_extended, load_weekly
from app.sco.services.db_repository import ensure_week_period
from app.sco.services.group_registry import register_groups
from app.sco.utils.excel_parser import detect_file_type
from app.sco.utils.numeric import safe_float, safe_int

_BACKEND_DIR = Path(__file__).resolve().parents[3]


def _doc_in_path() -> Path:
    p = Path(get_settings().sco_data_dir)
    if not p.is_absolute():
        p = (_BACKEND_DIR / p).resolve()
    p.mkdir(parents=True, exist_ok=True)
    return p


def extract_week_start_from_filename(filename: str) -> date | None:
    """
    Извлекает дату начала недели из имени файла.
    Поддерживает:
    - Качество 09032026.xlsx -> 2026-03-09 (DDMMYYYY)
    - Качество 2303.xlsx -> 23.03 текущего (или предыдущего) года (DDMM)
    - Качество 23.03.2026.xlsx (DD.MM.YYYY)
    - Количество 09032026.xlsx -> 2026-03-09 (DDMMYYYY)
    - report_2026-03-09.xlsx (YYYY-MM-DD)
    - ЦС СЦО 2026 09.03-15.03.xlsx
    """
    name = filename
    # DDMMYYYY (8 цифр подряд) -- "Качество 09032026.xlsx"
    m = re.search(r"(\d{2})(\d{2})(\d{4})", name)
    if m:
        dd, mm, yyyy = int(m.group(1)), int(m.group(2)), int(m.group(3))
        try:
            return date(yyyy, mm, dd)
        except ValueError:
            pass
    # YYYY-MM-DD -- "report_2026-03-09.xlsx"
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", name)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            pass
    # ЦС СЦО 2026 09.03-15.03
    m = re.search(r"(\d{4})\s+(\d{1,2})\.(\d{1,2})-(\d{1,2})\.(\d{1,2})", name)
    if m:
        year = int(m.group(1))
        d1, mo1 = int(m.group(2)), int(m.group(3))
        try:
            return date(year, mo1, d1)
        except ValueError:
            pass
    # 23.03.2026 или 23.03.26 (не часть более длинного числа)
    m = re.search(r"(?<![0-9])(\d{1,2})\.(\d{1,2})\.(\d{2}|\d{4})(?![0-9])", name)
    if m:
        d1, mo1 = int(m.group(1)), int(m.group(2))
        y_raw = m.group(3)
        yyyy = int(y_raw) if len(y_raw) == 4 else 2000 + int(y_raw)
        try:
            return date(yyyy, mo1, d1)
        except ValueError:
            pass
    # «Качество 2303.xlsx» — четыре цифры DDMM (год = текущий или предыдущий)
    if not re.search(r"\d{8}", name):
        m = re.search(r"(?<![0-9])(\d{2})(\d{2})(?![0-9])", name)
        if m:
            dd, mm = int(m.group(1)), int(m.group(2))
            if 1 <= mm <= 12 and 1 <= dd <= 31:
                for yyyy in (date.today().year, date.today().year - 1):
                    try:
                        return date(yyyy, mm, dd)
                    except ValueError:
                        pass
    return None


def _import_quality(session: Session, path: Path, week: ScoWeekPeriod) -> int:
    """Импортирует ScoQualityKpi из Excel-файла (делегирует в import_quality_from_data)."""
    return import_quality_from_data(session, load_report(path), week)


def import_quality_from_data(session: Session, data: dict, week: ScoWeekPeriod) -> int:
    """Импортирует QualityKPI из уже распарсенных данных (CSV/Excel)."""
    groups = data.get("groups", [])
    group_names = [g.get("group", "") for g in groups if g.get("group")]
    register_groups(group_names, source="quality_report")
    count = 0
    for g in groups:
        row = ScoQualityKpi(
            week_id=week.id,
            group_name=g.get("group", ""),
            total_plan=safe_float(g.get("total_plan")),
            total_fact=safe_float(g.get("total_fact")),
            quality_fact=safe_float(g.get("quality_fact")),
            quality_plan_pct=safe_float(g.get("quality_plan_pct")),
            timeliness_fact=safe_float(g.get("timeliness_fact")),
            timeliness_plan_pct=safe_float(g.get("timeliness_plan_pct")),
            operativity_fact=safe_float(g.get("operativity_fact")),
            operativity_plan_pct=safe_float(g.get("operativity_plan_pct")),
            independence_plan=safe_float(g.get("independence_plan")),
            independence_fact=safe_float(g.get("independence_fact")),
            resolution_time_plan=safe_float(g.get("resolution_time_plan")),
            resolution_time_fact=safe_float(g.get("resolution_time_fact")),
            wait_time_plan=safe_float(g.get("wait_time_plan")),
            wait_time_fact=safe_float(g.get("wait_time_fact")),
        )
        session.add(row)
        count += 1
    return count


def import_quality_extended_from_data(session: Session, data: dict, week: ScoWeekPeriod) -> int:
    """Импортирует QualityExtended из уже распарсенных данных (CSV/Excel)."""
    groups = data.get("groups", [])
    group_names = [g.get("group", "") for g in groups if g.get("group")]
    register_groups(group_names, source="quality_extended")
    count = 0
    for g in groups:
        row = ScoQualityExtended(
            week_id=week.id,
            group_name=g.get("group", ""),
            opened=safe_int(g.get("opened")),
            violated_ks=safe_int(g.get("violated_ks")),
            completed=safe_int(g.get("completed")),
            complaint=safe_int(g.get("complaint")),
            returned=safe_int(g.get("returned")),
            bad=safe_int(g.get("bad")),
            good=safe_int(g.get("good")),
            excellent=safe_int(g.get("excellent")),
            thanks=safe_int(g.get("thanks")),
            timeliness_fact=safe_float(g.get("timeliness_fact")),
            operativity_fact=safe_float(g.get("operativity_fact")),
            independence_fact=safe_float(g.get("independence_fact")),
        )
        session.add(row)
        count += 1
    return count


def _import_quality_extended(session: Session, path: Path, week: ScoWeekPeriod) -> int:
    """Импортирует QualityExtended из Excel-файла (делегирует в import_quality_extended_from_data)."""
    return import_quality_extended_from_data(session, load_report_extended(path), week)


def _import_weekly(session: Session, path: Path, week: ScoWeekPeriod) -> int:
    data = load_weekly(path)
    daily = data.get("daily", [])
    weekly_dict = data.get("weekly", {})

    count = 0
    for day_data in daily:
        date_str = str(day_data.get("date", ""))
        dm = ScoDailyMetric(
            week_id=week.id,
            date_str=date_str,
            input_flow=safe_float(day_data.get("Входной поток (всего)") or day_data.get("Входной поток")),
            digital_services=safe_float(day_data.get("Цифровые сервисы (всего)") or day_data.get("Цифровые сервисы")),
            robots=safe_float(day_data.get("Роботы")),
            chatbots=safe_float(day_data.get("Чат-боты")),
            asoz=safe_float(day_data.get("АС ОЗ")),
            not_asoz=safe_float(day_data.get("не АС ОЗ")),
        )
        session.add(dm)
        count += 1

    for metric_name, value in weekly_dict.items():
        if value is not None:
            ws = ScoWeeklySummary(week_id=week.id, metric_name=metric_name, value=safe_float(value))
            session.add(ws)
            count += 1

    return count


def _import_annual(session: Session, path: Path) -> int:
    """Импортирует «Отчёт ЦС СЦО за YYYY год» — создаёт недели из месячных листов."""
    data = load_annual_report(path)
    weeks_data = data.get("weeks", [])
    count = 0
    for wd in weeks_data:
        start_d = wd.get("start_date")
        if not start_d:
            continue
        week = ensure_week_period(session, start_d)
        has_weekly = (
            session.query(ScoWeeklySummary).filter_by(week_id=week.id).first() is not None
            or session.query(ScoDailyMetric).filter_by(week_id=week.id).first() is not None
        )
        if has_weekly:
            continue
        daily = wd.get("daily", [])
        weekly_dict = wd.get("weekly", {})
        for day_data in daily:
            date_str = str(day_data.get("date", ""))
            dm = ScoDailyMetric(
                week_id=week.id,
                date_str=date_str,
                input_flow=safe_float(day_data.get("Входной поток (всего)") or day_data.get("Входной поток")),
                digital_services=safe_float(day_data.get("Цифровые сервисы (всего)") or day_data.get("Цифровые сервисы")),
                robots=safe_float(day_data.get("Роботы")),
                chatbots=safe_float(day_data.get("Чат-боты")),
                asoz=safe_float(day_data.get("АС ОЗ")),
                not_asoz=safe_float(day_data.get("не АС ОЗ")),
            )
            session.add(dm)
            count += 1
        for metric_name, value in weekly_dict.items():
            if value is not None:
                ws = ScoWeeklySummary(week_id=week.id, metric_name=metric_name, value=safe_float(value))
                session.add(ws)
                count += 1
    return count


def scan_and_collect_files() -> list[tuple[Path, str, date | None]]:
    """
    Сканирует Doc/In/, возвращает список (path, file_type, week_start_date).
    Поддерживает: report, report_extended, weekly, annual.
    """
    doc_in = _doc_in_path()
    if not doc_in.exists():
        doc_in.mkdir(parents=True, exist_ok=True)
        return []

    result: list[tuple[Path, str, date | None]] = []

    for f in sorted(doc_in.glob("*.xlsx")):
        if f.name.startswith("~"):
            continue
        ftype = detect_file_type(f.name)
        if ftype in ("report", "report_extended", "weekly", "annual"):
            ws = extract_week_start_from_filename(f.name) if ftype != "annual" else None
            result.append((f, ftype, ws))

    return result


def run_import(skip_itogo: bool = True) -> list[dict[str, Any]]:
    """
    Выполняет импорт из Doc/In/. Возвращает список импортированных недель.
    skip_itogo: пропускать строки с группой «Итого» (по умолчанию True).
    """
    files = scan_and_collect_files()

    if not files:
        return []

    imported = []
    with SessionLocal() as session:
        annual_files = [(p, t, ws) for p, t, ws in files if t == "annual"]
        by_week: dict[date, list[tuple[Path, str]]] = {}
        for path, ftype, week_start in files:
            if ftype == "annual" or week_start is None:
                continue
            if week_start not in by_week:
                by_week[week_start] = []
            by_week[week_start].append((path, ftype))

        for path, _ftype, _ws in annual_files:
            n = _import_annual(session, path)
            if n > 0:
                session.commit()
                imported.append({"path": path.name, "imported": n, "type": "annual"})

        for week_start, file_list in sorted(by_week.items()):
            week = ensure_week_period(session, week_start)
            has_kpi = session.query(ScoQualityKpi).filter_by(week_id=week.id).first() is not None
            has_ext = session.query(ScoQualityExtended).filter_by(week_id=week.id).first() is not None
            has_weekly = (
                session.query(ScoWeeklySummary).filter_by(week_id=week.id).first() is not None
                or session.query(ScoDailyMetric).filter_by(week_id=week.id).first() is not None
            )

            for path, ftype in file_list:
                if ftype == "report" and not has_kpi:
                    data = load_report(path)
                    if skip_itogo:
                        data["groups"] = [g for g in (data.get("groups") or []) if str(g.get("group", "")).strip().lower() != "итого"]
                    import_quality_from_data(session, data, week)
                elif ftype == "report_extended" and not has_ext:
                    data = load_report_extended(path)
                    if skip_itogo:
                        data["groups"] = [g for g in (data.get("groups") or []) if str(g.get("group", "")).strip().lower() != "итого"]
                    import_quality_extended_from_data(session, data, week)
                elif ftype == "weekly" and not has_weekly:
                    _import_weekly(session, path, week)

            session.commit()
            imported.append({
                "week_id": week.id,
                "label": week.label,
                "start_date": week.start_date.isoformat(),
                "imported": True,
            })

    return imported
