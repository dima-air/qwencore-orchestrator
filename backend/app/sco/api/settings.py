"""
@file: settings.py
@description: API настроек модуля СЦО (ключи в app_settings с префиксом sco_).
@dependencies: FastAPI, AppSetting, app.sco.constants
@created: 2025-03-17
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import SessionLocal, get_db
from app.models.app_setting import AppSetting
from app.sco.constants import DEFAULTS, ENV_READONLY_KEYS
from app.sco.services.aihit_credentials import get_default_aihit_connection
from app.sco.services.settings_loader import SCO_SETTING_PREFIX

router = APIRouter()


def _db_key(short_key: str) -> str:
    return f"{SCO_SETTING_PREFIX}{short_key}"


def _load_from_db() -> dict[str, str]:
    result: dict[str, str] = {}
    with SessionLocal() as session:
        rows = (
            session.execute(select(AppSetting).where(AppSetting.key.startswith(SCO_SETTING_PREFIX)))
            .scalars()
            .all()
        )
        prefix_len = len(SCO_SETTING_PREFIX)
        for row in rows:
            short = row.key[prefix_len:]
            if short:
                result[short] = row.value
    return result


def _get_all_settings() -> dict[str, str]:
    """Короткие ключи: DEFAULTS, затем значения из БД (sco_*)."""
    out = dict(DEFAULTS)
    out.update(_load_from_db())
    return out


class SettingsUpdate(BaseModel):
    """Тело PUT-запроса: словарь key -> value (короткие ключи, как в DEFAULTS)."""

    settings: dict[str, str]


@router.get("/settings")
async def get_sco_settings():
    """Все настройки модуля СЦО."""
    return _get_all_settings()


@router.get("/aihit-connection-status")
async def get_aihit_connection_status(db: Session = Depends(get_db)) -> dict[str, object]:
    """
    Текущее подключение АИХ ИТ для синхронизации отчётов СЦО (без admin).
    Приоритет: активная запись в БД, иначе фоллбэк из .env.
    """
    row = get_default_aihit_connection(db)
    if row is not None:
        return {
            "source": "database",
            "name": row.name,
            "base_url": row.base_url,
            "username": row.username,
            "is_default": bool(row.is_default),
            "is_active": bool(row.is_active),
            "verify_tls": bool(row.verify_tls),
        }
    cfg = get_settings()
    host = (cfg.sco_aihit_base_url or "").strip()
    user = (cfg.sco_aihit_user or "").strip()
    return {
        "source": "env",
        "name": None,
        "base_url": host or None,
        "username": user or None,
        "is_default": False,
        "is_active": bool(host or user),
        "verify_tls": bool(cfg.sco_aihit_verify_tls),
        "note": "Нет активной записи в БД — используются переменные окружения (sco_aihit_*).",
    }


@router.put("/settings")
async def put_sco_settings(body: SettingsUpdate):
    """Обновление настроек (ключи из DEFAULTS, кроме readonly)."""
    allowed_keys = set(DEFAULTS.keys()) - ENV_READONLY_KEYS
    to_save = {k: str(v) for k, v in body.settings.items() if k in allowed_keys}
    if not to_save:
        return _get_all_settings()

    with SessionLocal() as session:
        for key, value in to_save.items():
            full_key = _db_key(key)
            row = session.execute(
                select(AppSetting).where(AppSetting.key == full_key)
            ).scalar_one_or_none()
            if row:
                row.value = value
            else:
                session.add(
                    AppSetting(
                        key=full_key,
                        value=value,
                        value_type="str",
                        group_name="sco",
                    )
                )
        session.commit()
    return _get_all_settings()
