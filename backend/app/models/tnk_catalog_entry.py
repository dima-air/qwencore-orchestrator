"""
@file: tnk_catalog_entry.py
@description: Строка каталога ТНК (замена Excel для списания трудозатрат).
@dependencies: sqlalchemy
@created: 2026-03-28
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class TnkCatalogEntry(Base):
    __tablename__ = "tnk_catalog_entries"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    catalog_type: Mapped[str] = mapped_column(String(32), nullable=False)
    system_name: Mapped[str | None] = mapped_column(String(256), nullable=True)
    system_type: Mapped[str | None] = mapped_column(String(128), nullable=True)
    process_name: Mapped[str] = mapped_column(String(512), nullable=False)
    subprocess_name: Mapped[str] = mapped_column(String(512), nullable=False)
    work_kind: Mapped[str] = mapped_column(String(512), nullable=False)
    tnk_name: Mapped[str] = mapped_column(String(1024), nullable=False)
    assignment: Mapped[str] = mapped_column(String(256), nullable=False)
    assignee_code_hint: Mapped[str | None] = mapped_column(String(128), nullable=True)
    resolution: Mapped[str | None] = mapped_column(String(512), nullable=True)
    short_description: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    full_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    pack_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
