"""
@file: scenario_schedule.py
@description: Pydantic-схемы CRUD для scenario_schedules.
@dependencies: pydantic
@created: 2026-04-13
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class ScenarioScheduleBase(BaseModel):
    scenario_slug: str = Field(..., min_length=2, max_length=100)
    title: str = Field(default="", max_length=255)
    schedule_type: Literal["cron", "interval", "once"]
    cron_expr: str | None = None
    interval_seconds: int | None = None
    run_at: datetime | None = None
    timezone: str = Field(default="UTC", max_length=64)
    payload_template: dict[str, Any] = Field(default_factory=dict)
    max_parallel_runs: int = Field(default=1, ge=1, le=50)
    enabled: bool = True


class ScenarioScheduleCreate(ScenarioScheduleBase):
    scenario_definition_id: uuid.UUID | None = None


class ScenarioScheduleUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=255)
    schedule_type: Literal["cron", "interval", "once"] | None = None
    cron_expr: str | None = None
    interval_seconds: int | None = None
    run_at: datetime | None = None
    timezone: str | None = Field(default=None, max_length=64)
    payload_template: dict[str, Any] | None = None
    max_parallel_runs: int | None = Field(default=None, ge=1, le=50)
    enabled: bool | None = None


class ScenarioScheduleRead(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    scenario_slug: str
    scenario_definition_id: uuid.UUID | None
    title: str
    enabled: bool
    schedule_type: str
    cron_expr: str | None
    interval_seconds: int | None
    run_at: datetime | None
    timezone: str
    payload_template: dict[str, Any]
    max_parallel_runs: int
    last_run_at: datetime | None
    next_run_at: datetime | None
    last_error: str | None
    created_by: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class ScenarioSchedulePreview(BaseModel):
    next_runs_utc: list[datetime] = Field(default_factory=list)
