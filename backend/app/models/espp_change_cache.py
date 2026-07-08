"""
@file: espp_change_cache.py
@description: Кеш списка изменений ЕСПП (GetChangeList) в БД для экрана списания без онлайн-запроса при открытии.
@dependencies: sqlalchemy
@created: 2026-03-26
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class EsppChangeCache(Base):
    """Строка кеша изменений для одного подключения ЕСПП (уникальна по паре connection + recordid)."""

    __tablename__ = "espp_change_cache"
    __table_args__ = (
        UniqueConstraint(
            "espp_connection_id",
            "recordid",
            name="uq_espp_change_cache_conn_recordid",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    espp_connection_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("espp_connections.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    recordid: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    title: Mapped[str] = mapped_column(Text, nullable=False, default="")
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
