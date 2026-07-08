"""
@file: recording_session.py
@description: Сессия рекордера интерфейсных сценариев (Playwright codegen + DOM-анализ).
@created: 2026-04-08
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String, Text, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.scenario_definition import ScenarioDefinition
    from app.models.user import User


class RecordingSession(Base):
    __tablename__ = "recording_sessions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False, index=True)

    target_url: Mapped[str] = mapped_column(String(500), nullable=False)
    # recording / stopped / error / saved
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="recording")
    # record / analyze / both
    mode: Mapped[str] = mapped_column(String(20), nullable=False, default="both")

    recorded_steps: Mapped[list | None] = mapped_column(JSON, nullable=True)
    page_analysis: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    generated_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    suggested_schema: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    recording_artifact: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    screenshots: Mapped[list | None] = mapped_column(JSON, nullable=True)
    total_steps: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    browser_pid: Mapped[int | None] = mapped_column(Integer, nullable=True)

    saved_scenario_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("scenario_definitions.id", ondelete="SET NULL"),
        nullable=True,
    )
    saved_scenario_slug: Mapped[str | None] = mapped_column(String(100), nullable=True)
    saved_scenario_title: Mapped[str | None] = mapped_column(String(255), nullable=True)

    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    stopped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped[User | None] = relationship("User")
    saved_scenario: Mapped[ScenarioDefinition | None] = relationship("ScenarioDefinition")
