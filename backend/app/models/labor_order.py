"""
@file: labor_order.py
@description: Журнал нарядов учёта трудозатрат (ЕСПП Web).
@dependencies: sqlalchemy
@created: 2026-03-28
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, String, Text, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.espp_connection import EsppConnection
    from app.models.executor import Executor
    from app.models.tnk_catalog_entry import TnkCatalogEntry


class LaborOrder(Base):
    __tablename__ = "labor_orders"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    batch_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    espp_connection_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("espp_connections.id", ondelete="CASCADE"), nullable=False
    )
    executor_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("executors.id", ondelete="CASCADE"), nullable=False
    )
    change_recordid: Mapped[str] = mapped_column(String(128), nullable=False)
    subprocess_name: Mapped[str] = mapped_column(String(512), nullable=False)
    work_kind: Mapped[str] = mapped_column(String(512), nullable=False)
    tnk_catalog_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tnk_catalog_entries.id", ondelete="SET NULL"), nullable=True
    )
    result_log: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    external_order_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    celery_task_id: Mapped[str | None] = mapped_column(String(128), nullable=True)

    espp_connection: Mapped[EsppConnection] = relationship("EsppConnection")
    executor: Mapped[Executor] = relationship("Executor")
    tnk_catalog_entry: Mapped[TnkCatalogEntry | None] = relationship("TnkCatalogEntry")
