"""
@file: robin_import.py
@description: ORM-модель истории импортов Robin-роботов (.itrobot/.rfs → BrowserScenario).
@created: 2026-04-08
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from typing import TYPE_CHECKING

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.user import User


class RobinImport(Base):
    __tablename__ = "robin_imports"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    # Источник файла
    source_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    source_format: Mapped[str] = mapped_column(String(16), nullable=False)  # "itrobot" | "rfs"

    # Результат анализа
    robot_type: Mapped[str] = mapped_column(String(16), nullable=False, default="browser")
    compatibility_score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_actions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    # Генерированный slug и заголовок
    slug: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)

    # Сгенерированный Python-код и схема параметров
    generated_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    parameters_schema: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    # Полный отчёт валидации (issues, warnings, errors)
    validation_report: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    # Статус: "validated" | "imported" | "failed"
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="validated")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    user: Mapped[User | None] = relationship("User")
