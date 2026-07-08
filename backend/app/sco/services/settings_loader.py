"""
@file: settings_loader.py
@description: Настройки модуля СЦО из app_settings (ключи с префиксом sco_).
@dependencies: sqlalchemy, app.db.session, app.models.app_setting
@created: 2026-03-25
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.app_setting import AppSetting
from app.sco.constants import DEFAULTS

SCO_SETTING_PREFIX = "sco_"


def _db_key(short_key: str) -> str:
    return f"{SCO_SETTING_PREFIX}{short_key}"


def _load_setting(key: str) -> str:
    with SessionLocal() as session:
        row = (
            session.execute(select(AppSetting).where(AppSetting.key == _db_key(key)))
            .scalar_one_or_none()
        )
        if row and row.value:
            return row.value
    return DEFAULTS.get(key, "")


def _lines_to_list(val: str) -> list[str]:
    if not val or not str(val).strip():
        return []
    return [s.strip() for s in str(val).splitlines() if s.strip()]


def _comma_to_list(val: str) -> list[str]:
    if not val or not str(val).strip():
        return []
    return [s.strip() for s in str(val).split(",") if s.strip()]


def get_filter_exclude_groups() -> list[str]:
    val = _load_setting("filter_exclude_groups")
    return _comma_to_list(val) if val else ["УДХ"]


def get_filter_sco_services() -> list[str]:
    val = _load_setting("filter_sco_services")
    if val:
        return _lines_to_list(val)
    return _lines_to_list(DEFAULTS.get("filter_sco_services", ""))


def get_filter_sco_types() -> list[str]:
    val = _load_setting("filter_sco_types")
    if val:
        return _lines_to_list(val)
    return _lines_to_list(DEFAULTS.get("filter_sco_types", ""))


def get_filter_zhed_list() -> list[str]:
    val = _load_setting("filter_zhed_list")
    if val:
        return _lines_to_list(val)
    return _lines_to_list(DEFAULTS.get("filter_zhed_list", ""))


def get_filter_report_path() -> str:
    val = _load_setting("filter_report_path")
    return val.strip() if val else DEFAULTS.get("filter_report_path", "")


def get_filter_report_rakurs() -> str:
    val = _load_setting("filter_report_rakurs")
    return val.strip() if val else "ЦТС"


def get_filter_report_cts() -> str:
    val = _load_setting("filter_report_cts")
    return val.strip() if val else "ПИК"


def get_filter_report_request_types() -> list[str]:
    val = _load_setting("filter_report_request_types")
    if val:
        return _comma_to_list(val)
    return ["АСОЗ", "не АСОЗ"]


def get_sync_overnight_enabled() -> bool:
    v = _load_setting("sync_overnight_enabled")
    return str(v).strip().lower() in ("true", "1", "yes")


def get_sync_schedule_hour() -> int:
    v = _load_setting("sync_schedule_hour")
    try:
        return int(str(v).strip()) if v else 8
    except ValueError:
        return 8


def get_sync_interval_minutes() -> int:
    v = _load_setting("sync_interval_minutes")
    try:
        return int(str(v).strip()) if v else 30
    except ValueError:
        return 30


def get_sync_reference_start() -> date:
    val = _load_setting("sync_reference_start")
    if val:
        try:
            return datetime.strptime(str(val).strip()[:10], "%Y-%m-%d").date()
        except ValueError:
            pass
    return date(2026, 1, 1)


def get_quality_report_path() -> str:
    val = _load_setting("quality_report_path")
    return val.strip() if val else DEFAULTS.get("quality_report_path", "")


def get_quality_report_breakdown() -> str:
    val = _load_setting("quality_report_breakdown")
    return val.strip() if val else DEFAULTS.get("quality_report_breakdown", "")


def get_quality_report_zhic() -> str:
    val = _load_setting("quality_report_zhic")
    return val.strip() if val else (DEFAULTS.get("quality_report_zhic") or "ПИК")


def get_quality_report_detail() -> str:
    val = _load_setting("quality_report_detail")
    return val.strip() if val else (DEFAULTS.get("quality_report_detail") or "да")


def get_rg_dashboard_poligon() -> list[str]:
    val = _load_setting("rg_dashboard_poligon")
    if val:
        return _lines_to_list(val)
    return _lines_to_list(DEFAULTS.get("rg_dashboard_poligon", ""))


def get_rg_dashboard_request_type() -> str:
    val = _load_setting("rg_dashboard_request_type")
    return val.strip() if val else (DEFAULTS.get("rg_dashboard_request_type") or "Не АСОЗ")


def get_dynamics_report_path() -> str:
    val = _load_setting("dynamics_report_path")
    return val.strip() if val else DEFAULTS.get("dynamics_report_path", "")


def get_dynamics_report_poligon() -> list[str]:
    val = _load_setting("dynamics_report_poligon")
    if val:
        return _lines_to_list(val)
    return _lines_to_list(DEFAULTS.get("dynamics_report_poligon", ""))


def get_dynamics_report_cts() -> str:
    val = _load_setting("dynamics_report_cts")
    return val.strip() if val else DEFAULTS.get("dynamics_report_cts", "ОЦТС")


def get_timeliness_report_path() -> str:
    val = _load_setting("timeliness_report_path")
    return val.strip() if val else DEFAULTS.get("timeliness_report_path", "")


def get_timeliness_report_sots() -> str:
    val = _load_setting("timeliness_report_sots")
    return val.strip() if val else DEFAULTS.get("timeliness_report_sots", "СЦО")


def get_quality_dashboard_groups() -> list[str]:
    """Имена РГ для дашбордов качества (точное совпадение, порядок строк = порядок на графике). Пусто — не фильтровать по списку."""
    val = _load_setting("quality_dashboard_groups")
    if val is not None and str(val).strip():
        return _lines_to_list(str(val))
    return _lines_to_list(DEFAULTS.get("quality_dashboard_groups", ""))
