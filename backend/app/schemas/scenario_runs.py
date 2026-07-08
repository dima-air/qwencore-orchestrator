"""
@file: scenario_runs.py
@description: Схемы журнала запусков сценариев.
@created: 2026-03-23
"""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ScenarioRunListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime
    finished_at: datetime | None
    scenario_slug: str
    scenario_type: str = "api"
    trigger: str
    celery_task_id: str | None
    status: str
    duration_ms: int | None
    parameters_summary: dict[str, Any] | None
    result_summary: dict[str, Any] | None
    error_message: str | None
    user_login: str | None = None
    sdo_connection_name: str | None = None


class ScenarioRunListResponse(BaseModel):
    items: list[ScenarioRunListItem]
    total: int = Field(description="Число строк с учётом фильтра (до пагинации)")

