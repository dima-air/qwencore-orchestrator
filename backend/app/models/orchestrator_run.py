"""
@file: orchestrator_run.py
@description: Журнал тикетов оркестратора (PostgreSQL) — дополнение к Redis и scenario_runs.
@dependencies: sqlalchemy
@created: 2026-04-10
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.scenario_run import ScenarioRun
    from app.models.user import User


class OrchestratorRun(Base):
    __tablename__ = "orchestrator_runs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    ticket_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    scenario_slug: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    scenario_run_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("scenario_runs.id", ondelete="SET NULL"), nullable=True, index=True
    )
    celery_task_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    execution_mode: Mapped[str] = mapped_column(String(16), nullable=False, default="auto")
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    is_browser: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="running", index=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    extra: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    scenario_run: Mapped[ScenarioRun | None] = relationship("ScenarioRun")
    created_by: Mapped[User | None] = relationship("User")
