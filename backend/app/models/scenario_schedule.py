"""
@file: scenario_schedule.py
@description: Расписания запусков сценариев (cron / interval / one-time) — источник для Celery Beat poller.
@dependencies: sqlalchemy, users, scenario_definitions
@created: 2026-04-13
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String, Text, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.scenario_definition import ScenarioDefinition
    from app.models.user import User


class ScenarioSchedule(Base):
    """Плановый запуск сценария; фактический старт — через enqueue → scenario_runs."""

    __tablename__ = "scenario_schedules"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)

    scenario_slug: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    scenario_definition_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("scenario_definitions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    title: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)

    # cron | interval | once
    schedule_type: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    cron_expr: Mapped[str | None] = mapped_column(String(256), nullable=True)
    interval_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="UTC")

    payload_template: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    max_parallel_runs: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_run_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    user: Mapped[User | None] = relationship("User")
    scenario_definition: Mapped[ScenarioDefinition | None] = relationship("ScenarioDefinition")
