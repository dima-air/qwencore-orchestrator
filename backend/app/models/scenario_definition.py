"""
@file: scenario_definition.py
@description: Динамически созданные сценарии (конструктор, рекордер, Robin-импорт).
    В отличие от статических сценариев в SCENARIOS registry — хранятся в БД.
@created: 2026-04-08
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String, Text, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.user import User


class ScenarioDefinition(Base):
    __tablename__ = "scenario_definitions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    version: Mapped[str] = mapped_column(String(20), nullable=False, default="1.0.0")

    # api / browser / hybrid
    scenario_type: Mapped[str] = mapped_column(String(20), nullable=False)
    category: Mapped[str] = mapped_column(String(50), nullable=False, default="orchestrator", index=True)
    # manual / builder / robin_import / recorder
    source: Mapped[str] = mapped_column(String(30), nullable=False, default="manual", index=True)

    # JSON AST сценария (шаги, связи, переменные) — для конструктора
    definition_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # Скомпилированный Python-код
    compiled_python: Mapped[str | None] = mapped_column(Text, nullable=True)
    # JSON Schema для FormRenderer
    parameters_schema: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # SCENARIO_UI метаданные (guide, sdo_usage, catalog_risk, target_system)
    ui_meta: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    # USS v3.0: фрагменты манифеста (retry, timeout, очередь, entrypoint, …)
    execution_config: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    connection_requirements: Mapped[Any | None] = mapped_column(JSON, nullable=True)
    security_policy: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    compatibility_spec: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    artifacts_spec: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    user: Mapped[User | None] = relationship("User")
