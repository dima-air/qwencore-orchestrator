"""
@file: groups_router.py
@description: API справочника рабочих групп
@dependencies: FastAPI, group_registry
@created: 2025-03-17
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.sco.services.group_registry import (
    acknowledge_all,
    delete_group,
    get_all_groups,
    get_new_groups_count,
    toggle_all,
    update_group,
)

router = APIRouter()


class GroupEnabledUpdate(BaseModel):
    enabled: bool


class GroupToggleAllBody(BaseModel):
    enabled: bool


@router.get("/groups")
async def get_groups():
    """Возвращает полный справочник групп."""
    return get_all_groups()


@router.get("/groups/new-count")
async def get_new_count():
    """Количество непросмотренных групп (для бейджа)."""
    return {"count": get_new_groups_count()}


@router.put("/groups/{name:path}")
async def put_group(name: str, body: GroupEnabledUpdate):
    """Обновляет enabled для группы."""
    if not name or not name.strip():
        raise HTTPException(status_code=400, detail="Имя группы не задано")
    update_group(name.strip(), body.enabled)
    return {"ok": True}


@router.post("/groups/acknowledge")
async def post_acknowledge():
    """Подтверждает все новые группы (сбрасывает is_new)."""
    count = acknowledge_all()
    return {"acknowledged": count}


@router.post("/groups/toggle-all")
async def post_toggle_all(body: GroupToggleAllBody):
    """Вкл/выкл все группы разом."""
    count = toggle_all(body.enabled)
    return {"updated": count}


@router.delete("/groups/{name:path}")
async def delete_group_endpoint(name: str):
    """Удаляет группу из справочника."""
    if not name or not name.strip():
        raise HTTPException(status_code=400, detail="Имя группы не задано")
    if not delete_group(name.strip()):
        raise HTTPException(status_code=404, detail="Группа не найдена")
    return {"ok": True}
