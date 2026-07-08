"""
@file: notifications.py
@description: Схемы API уведомлений SmartLMS.
@created: 2026-04-09
"""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class NotificationListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str = Field(description="Стабильный идентификатор уведомления")
    source_id: uuid.UUID | None = Field(default=None, description="UUID исходной записи (например scenario_run)")
    kind: Literal["scenario", "orchestrator", "system"] = "scenario"
    severity: Literal["info", "success", "warning", "error"] = "info"
    title: str
    message: str | None = None
    created_at: datetime
    read: bool = False
    to: str | None = Field(default=None, description="Внутренний маршрут фронтенда")


class NotificationListResponse(BaseModel):
    items: list[NotificationListItem]
    total: int


class NotificationAck(BaseModel):
    ok: bool = True
