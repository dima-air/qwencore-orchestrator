"""
@file: espp_connection.py
@description: Подключение к ЕСПП (REST + веб SM9) для модуля учёта трудозатрат.
@dependencies: sqlalchemy
@created: 2026-03-28
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, LargeBinary, String, Text, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class EsppConnection(Base):
    __tablename__ = "espp_connections"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    rest_base_url: Mapped[str] = mapped_column(String(512), nullable=False)
    web_base_url: Mapped[str] = mapped_column(String(512), nullable=False)
    rest_user_enc: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    rest_password_enc: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    default_view_query: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    verify_tls: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
