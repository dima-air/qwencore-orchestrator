"""
@file: orchestrator_idempotency.py
@description: Хранение Idempotency-Key для POST /api/orchestrator/submit при недоступном Redis.
@dependencies: sqlalchemy
@created: 2026-04-13
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class OrchestratorIdempotency(Base):
    """Дедупликация оркестратора по (user_id, client_key), пока не истёк TTL."""

    __tablename__ = "orchestrator_idempotency_keys"
    __table_args__ = (
        UniqueConstraint("user_id", "client_key", name="uq_orch_idem_user_client_key"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    client_key: Mapped[str] = mapped_column(String(128), nullable=False)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    response_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
