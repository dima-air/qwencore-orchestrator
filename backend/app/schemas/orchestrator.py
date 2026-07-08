"""
@file: orchestrator.py
@description: Схемы API оркестратора сценариев (очередь, тикеты).
@created: 2026-04-08
"""

from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field


ExecutionMode = Literal["headless", "headed", "auto"]


class OrchestratorSubmitRequest(BaseModel):
    scenario_slug: str = Field(..., min_length=1, max_length=128)
    params: dict[str, Any] = Field(default_factory=dict)
    execution_mode: ExecutionMode = "auto"
    priority: int = Field(default=5, ge=1, le=10)
    schedule_id: UUID | None = Field(
        default=None,
        description="UUID расписания — при постановке из планировщика; иначе None (ручной фон).",
    )


class OrchestratorBatchItem(BaseModel):
    scenario_slug: str
    params: dict[str, Any] = Field(default_factory=dict)
    execution_mode: ExecutionMode = "auto"
    priority: int = Field(default=5, ge=1, le=10)
    idempotency_key: str | None = Field(
        default=None,
        max_length=128,
        description="Дедупликация как у заголовка Idempotency-Key для POST /submit; при POST /submit/batch с заголовком Idempotency-Key игнорируется (дедуп только пакета).",
    )


class OrchestratorBatchRequest(BaseModel):
    scenarios: list[OrchestratorBatchItem]
    strategy: Literal["parallel", "sequential", "parallel_then"] = "parallel"


class OrchestratorTicketResponse(BaseModel):
    ticket_id: str
    scenario_slug: str
    celery_task_id: str
    scenario_run_id: UUID | None = None
    execution_mode: ExecutionMode
    priority: int
    status: Literal["queued", "running", "completed", "failed", "cancelled"] = "queued"


class OrchestratorRunRow(BaseModel):
    ticket_id: str
    scenario_slug: str
    execution_mode: ExecutionMode
    status: str
    progress_pct: int = 0
    progress_message: str = ""
    celery_task_id: str = ""
    scenario_run_id: UUID | None = None
    started_at: str = ""
    trigger: str = "manual"
    schedule_id: str | None = None
    priority: int = 5


class OrchestratorLaunchParamsResponse(BaseModel):
    """Снимок параметров запуска из журнала (для предзаполнения формы повторного запуска)."""

    scenario_slug: str
    execution_mode: ExecutionMode = "auto"
    priority: int = 5
    params: dict[str, Any] = Field(default_factory=dict)


class OrchestratorQueueDepthResponse(BaseModel):
    queued: int
    active: int
    max_concurrent: int
    available_slots: int


class OrchestratorHealthResponse(OrchestratorQueueDepthResponse):
    redis_ok: bool
    queue_sla_seconds: int = Field(
        default=600,
        ge=30,
        le=86400,
        description="Порог SLA ожидания в очереди (ScenarioRun queued→running), из app_settings / ORCHESTRATOR_QUEUE_SLA_SECONDS.",
    )
    queued_over_sla_count: int = Field(
        default=0,
        ge=0,
        description="Число запусков с trigger=orchestrator в статусе queued дольше queue_sla_seconds (по created_at).",
    )


class OrchestratorHistoryRow(BaseModel):
    """Запись журнала `orchestrator_runs` (PostgreSQL)."""

    id: UUID
    ticket_id: str
    scenario_slug: str
    scenario_run_id: UUID | None = None
    celery_task_id: str
    execution_mode: ExecutionMode
    priority: int
    is_browser: bool
    status: str
    created_at: str
    finished_at: str | None = None
    trigger: str = "manual"
    schedule_id: str | None = None
