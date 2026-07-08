"""
@file: executor.py
@description: Исполнитель ЕСПП (логин/пароль для сценария наряда; хранятся открытым текстом по требованию интеграции).
@dependencies: sqlalchemy
@created: 2026-03-28
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.user import User


class Executor(Base):
    __tablename__ = "executors"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    espp_login: Mapped[str] = mapped_column(String(256), nullable=False, default="")
    espp_password: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    espp_assignee_code: Mapped[str] = mapped_column(String(128), nullable=False)
    source_personnel_id: Mapped[str | None] = mapped_column(
        String(128), nullable=True, index=True, default=None
    )
    gender: Mapped[str | None] = mapped_column(String(8), nullable=True, default=None)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    user: Mapped[User | None] = relationship("User")
