"""
@file: sdo_connection.py
@description: Подключение к экземпляру СДО Mirapolis.
@dependencies: sqlalchemy
@created: 2026-03-23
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


class SdoConnection(Base):
    __tablename__ = "sdo_connections"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    base_url: Mapped[str] = mapped_column(String(512), nullable=False)
    appid: Mapped[str] = mapped_column(String(128), nullable=False)
    secretkey_enc: Mapped[bytes] = mapped_column(nullable=False)
    environment: Mapped[str] = mapped_column(String(32), nullable=False, default="production")
    api_version: Mapped[str] = mapped_column(String(16), nullable=False, default="v2")
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    verify_tls: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    web_login_enc: Mapped[bytes | None] = mapped_column(nullable=True)
    web_password_enc: Mapped[bytes | None] = mapped_column(nullable=True)
    last_health_check: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_health_status: Mapped[str | None] = mapped_column(String(64), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    created_by_user: Mapped[User | None] = relationship("User", back_populates="sdo_connections")
