"""
@file: tasks.py
@description: Схемы ответов API фоновых задач.
@created: 2026-03-24
"""

from uuid import UUID

from pydantic import BaseModel, Field


class TaskStarted(BaseModel):
    task_id: str = Field(..., description="Идентификатор Celery для SSE /api/tasks/{task_id}/stream")
    scenario_run_id: UUID | None = Field(
        default=None,
        description="Запись журнала scenario_runs (если создана при старте)",
    )
    scenario_slug: str | None = Field(
        default=None,
        description="Slug сценария в каталоге (удобно для ссылки на журнал)",
    )
