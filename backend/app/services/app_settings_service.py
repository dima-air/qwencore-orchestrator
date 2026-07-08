"""
@file: app_settings_service.py
@description: Чтение настроек из БД; сиды для SQLite dev; параметры Celery beat; merge реестра.
@dependencies: sqlalchemy, app.models.app_setting, app.services.app_settings_registry
@created: 2026-03-25
"""

from __future__ import annotations

import logging

from sqlalchemy import func, inspect, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import engine
from app.models.app_setting import AppSetting
from app.services.app_settings_registry import (
    GLOBAL_APP_SETTINGS,
    REGISTRY_BY_KEY,
    append_extra_db_rows,
    is_sco_setting_key,
    merged_registry_setting_rows,
    registry_keys,
)

logger = logging.getLogger(__name__)


def get_int_setting(db: Session, key: str, default: int) -> int:
    row = db.get(AppSetting, key)
    if row is None:
        return default
    try:
        return int(str(row.value).strip())
    except ValueError:
        return default


def get_bool_setting(db: Session, key: str, default: bool) -> bool:
    row = db.get(AppSetting, key)
    if row is None:
        return default
    v = str(row.value).strip().lower()
    if v in ("1", "true", "yes", "on"):
        return True
    if v in ("0", "false", "no", "off"):
        return False
    return default


def get_str_setting(db: Session | None, key: str, default: str) -> str:
    """Строковое значение из app_settings; при db is None — default."""
    if db is None:
        return default
    row = db.get(AppSetting, key)
    if row is None or row.value is None:
        return default
    return str(row.value)


def registry_str_default(key: str) -> str:
    """Дефолт из реестра глобальных настроек (для сидов и UI); не из переменных окружения."""
    defn = REGISTRY_BY_KEY.get(key)
    if defn is None:
        return ""
    return defn.default_str(get_settings())


def get_str_setting_db(db: Session | None, key: str) -> str:
    """Строка из БД; если строки нет — дефолт из реестра (канон для ключей из GLOBAL_APP_SETTINGS)."""
    if db is None:
        return registry_str_default(key)
    row = db.get(AppSetting, key)
    if row is None or row.value is None:
        return registry_str_default(key)
    return str(row.value)


def get_int_setting_db(db: Session | None, key: str) -> int:
    raw = get_str_setting_db(db, key)
    try:
        return int(str(raw).strip())
    except ValueError:
        try:
            return int(registry_str_default(key).strip())
        except ValueError:
            return 0


def get_bool_setting_db(db: Session | None, key: str) -> bool:
    v = get_str_setting_db(db, key).strip().lower()
    if v in ("1", "true", "yes", "on"):
        return True
    if v in ("0", "false", "no", "off"):
        return False
    return False


def read_celery_schedule_overrides() -> tuple[int, bool, int]:
    """
    Интервал beat (минуты), включён ли beat, лимит времени задачи (сек).
    Без таблицы app_settings — значения из env (Settings).
    """
    settings = get_settings()
    interval = settings.sdo_health_beat_interval_minutes
    enabled = settings.celery_beat_enabled
    ttl = settings.celery_task_time_limit

    try:
        if "app_settings" not in inspect(engine).get_table_names():
            return interval, enabled, ttl
    except Exception:
        logger.debug("read_celery_schedule_overrides: пропуск чтения БД", exc_info=True)
        return interval, enabled, ttl

    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        interval = get_int_setting(db, "sdo_health_beat_interval_minutes", interval)
        enabled = get_bool_setting(db, "celery_beat_enabled", enabled)
        ttl = get_int_setting(db, "celery_task_time_limit", ttl)
        interval = max(1, min(59, interval))
        ttl = max(60, ttl)
        return interval, enabled, ttl
    finally:
        db.close()


def list_merged_app_settings_dicts(db: Session) -> list[dict[str, str | None]]:
    """Каталог глобальных настроек: реестр + фоллбэк на Settings; в конце — прочие строки БД (кроме sco_*)."""
    settings = get_settings()
    rows = db.scalars(select(AppSetting)).all()
    by_key = {r.key: r for r in rows}
    merged = merged_registry_setting_rows(by_key, settings)
    append_extra_db_rows(merged, rows, registry_keys())
    return merged


def seed_app_settings_if_empty(db: Session) -> int:
    """Вставить дефолты реестра из Settings, если таблица пуста. Возвращает число вставленных строк."""
    n = db.scalar(select(func.count()).select_from(AppSetting))
    if n and int(n) > 0:
        return 0
    settings = get_settings()
    orm_rows = [
        AppSetting(
            key=defn.key,
            value=defn.default_str(settings),
            value_type=defn.value_type,
            label=defn.label,
            group_name=defn.group_name,
            description=defn.description,
        )
        for defn in GLOBAL_APP_SETTINGS
    ]
    db.add_all(orm_rows)
    db.commit()
    return len(orm_rows)


def resolve_app_name(db: Session, settings: Settings | None = None) -> str:
    """Эффективное имя приложения: БД app_name, иначе Settings.app_name."""
    s = settings or get_settings()
    row = db.get(AppSetting, "app_name")
    if row is not None and str(row.value).strip():
        return str(row.value).strip()
    return s.app_name


def resolve_app_subtitle(db: Session) -> str:
    row = db.get(AppSetting, "app_subtitle")
    if row is not None and str(row.value).strip():
        return str(row.value).strip()
    return "Оркестратор СДО"


def validate_and_normalize_setting_value(key: str, raw: str) -> str:
    """
    Нормализация и проверка значения для app_settings.
    Raises ValueError с текстом для HTTP 400.
    """
    meta = REGISTRY_BY_KEY.get(key)
    stripped = raw.strip()
    if meta is None:
        return stripped
    if meta.value_type == "bool":
        low = stripped.lower()
        if low in ("1", "true", "yes", "on"):
            return "true"
        if low in ("0", "false", "no", "off"):
            return "false"
        raise ValueError("Для логического поля укажите true/false")
    if meta.value_type == "int":
        if not stripped:
            raise ValueError("Пустое значение для целого числа")
        try:
            n = int(stripped, 10)
        except ValueError as e:
            raise ValueError("Ожидается целое число") from e
        if key == "sdo_health_beat_interval_minutes" and not (1 <= n <= 59):
            raise ValueError("Интервал проверки СДО: от 1 до 59 минут")
        if key == "celery_task_time_limit" and n < 60:
            raise ValueError("Лимит Celery: не менее 60 секунд")
        if key == "ollama_timeout_seconds" and not (30 <= n <= 900):
            raise ValueError("Таймаут LLM: от 30 до 900 секунд")
        if key == "max_upload_bytes" and not (1024 <= n <= 200 * 1024 * 1024):
            raise ValueError("Макс. размер файла: от 1 КБ до 200 МБ")
        if key == "multipart_max_files" and not (100 <= n <= 500_000):
            raise ValueError("Multipart max files: от 100 до 500000")
        if key == "multipart_max_fields" and not (100 <= n <= 500_000):
            raise ValueError("Multipart max fields: от 100 до 500000")
        if (
            key
            in (
                "scenario_runs_retention_days",
                "scenario_runs_max_records",
                "stored_files_retention_days",
            )
            and n < 0
        ):
            raise ValueError("Значение не может быть отрицательным")
        return str(n)
    if meta.value_type == "str" and key == "ai_llm_provider":
        low = (stripped.lower() if stripped else "ollama")
        if low not in ("ollama", "openai_compatible", "deepseek", "groq", "mistral"):
            raise ValueError(
                "Провайдер LLM: ollama, openai_compatible, deepseek, groq или mistral"
            )
        return low
    return stripped


def may_edit_setting_key(key: str, row_exists: bool) -> bool:
    """Редактирование: ключ из реестра, либо существующая строка БД (не sco_*)."""
    if is_sco_setting_key(key):
        return False
    if key in REGISTRY_BY_KEY:
        return True
    return row_exists
