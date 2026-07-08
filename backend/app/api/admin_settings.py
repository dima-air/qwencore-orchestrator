"""
@file: admin_settings.py
@description: API настроек приложения (таблица app_settings) для админки.
@dependencies: fastapi, sqlalchemy
@created: 2026-03-25
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_admin
from app.models.app_setting import AppSetting
from app.models.user import User
from app.services.app_settings_registry import REGISTRY_BY_KEY
from app.services.app_settings_service import (
    list_merged_app_settings_dicts,
    may_edit_setting_key,
    validate_and_normalize_setting_value,
)

_MULTIPART_KEYS = frozenset({"multipart_max_files", "multipart_max_fields"})

router = APIRouter(prefix="/admin/settings", tags=["admin-settings"])


class AppSettingItem(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    key: str
    value: str
    value_type: str = Field(serialization_alias="valueType")
    label: str | None = None
    group_name: str | None = Field(None, serialization_alias="groupName")
    description: str | None = None


class AppSettingListResponse(BaseModel):
    items: list[AppSettingItem]


@router.get("", response_model=AppSettingListResponse)
def list_app_settings(
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> AppSettingListResponse:
    merged = list_merged_app_settings_dicts(db)
    return AppSettingListResponse(
        items=[
            AppSettingItem(
                key=str(m["key"]),
                value=str(m["value"] or ""),
                value_type=str(m["value_type"] or "str"),
                label=m["label"],
                group_name=m["group_name"],
                description=m["description"],
            )
            for m in merged
        ]
    )


class AppSettingUpdateBody(BaseModel):
    value: str


@router.put("/{key}", response_model=AppSettingItem)
def update_app_setting(
    key: str,
    body: AppSettingUpdateBody,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> AppSettingItem:
    row = db.get(AppSetting, key)
    if not may_edit_setting_key(key, row is not None):
        raise HTTPException(
            status_code=404,
            detail="Ключ не найден или относится к модулю СЦО (настройки СЦО — отдельный экран).",
        )
    try:
        normalized = validate_and_normalize_setting_value(key, body.value)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    meta = REGISTRY_BY_KEY.get(key)
    if row is None:
        if meta is None:
            raise HTTPException(status_code=404, detail="Настройка не найдена")
        row = AppSetting(
            key=key,
            value=normalized,
            value_type=meta.value_type,
            label=meta.label,
            group_name=meta.group_name,
            description=meta.description,
        )
        db.add(row)
    else:
        row.value = normalized
    row.updated_by_id = user.id
    db.commit()
    db.refresh(row)
    if key in _MULTIPART_KEYS:
        from app.core.starlette_multipart import apply_starlette_multipart_limits

        apply_starlette_multipart_limits()
    return AppSettingItem(
        key=row.key,
        value=row.value,
        value_type=row.value_type,
        label=row.label,
        group_name=row.group_name,
        description=row.description,
    )
