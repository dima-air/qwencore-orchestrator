"""Таблица orchestrator_idempotency_keys (Idempotency-Key без Redis).

@created: 2026-04-13
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20260413_0013_orch_idem"
down_revision = "20260413_0012_scenario_schedules"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "orchestrator_idempotency_keys" in set(insp.get_table_names()):
        return
    op.create_table(
        "orchestrator_idempotency_keys",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("client_key", sa.String(length=128), nullable=False),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("response_json", sa.JSON(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "client_key", name="uq_orch_idem_user_client_key"),
    )
    op.create_index(
        op.f("ix_orchestrator_idempotency_keys_user_id"),
        "orchestrator_idempotency_keys",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_orchestrator_idempotency_keys_expires_at"),
        "orchestrator_idempotency_keys",
        ["expires_at"],
        unique=False,
    )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "orchestrator_idempotency_keys" not in set(insp.get_table_names()):
        return
    op.drop_index(
        op.f("ix_orchestrator_idempotency_keys_expires_at"),
        table_name="orchestrator_idempotency_keys",
    )
    op.drop_index(
        op.f("ix_orchestrator_idempotency_keys_user_id"),
        table_name="orchestrator_idempotency_keys",
    )
    op.drop_table("orchestrator_idempotency_keys")
