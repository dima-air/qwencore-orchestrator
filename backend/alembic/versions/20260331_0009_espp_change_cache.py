"""Таблица espp_change_cache — кеш списка изменений ЕСПП в БД.

@created: 2026-03-31
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20260331_0009_espp_change_cache"
down_revision = "20260330_0008_sco_module"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "espp_change_cache",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("espp_connection_id", sa.Uuid(), nullable=False),
        sa.Column("recordid", sa.String(length=128), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["espp_connection_id"],
            ["espp_connections.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "espp_connection_id",
            "recordid",
            name="uq_espp_change_cache_conn_recordid",
        ),
    )
    op.create_index(
        op.f("ix_espp_change_cache_espp_connection_id"),
        "espp_change_cache",
        ["espp_connection_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_espp_change_cache_recordid"),
        "espp_change_cache",
        ["recordid"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_espp_change_cache_recordid"), table_name="espp_change_cache")
    op.drop_index(op.f("ix_espp_change_cache_espp_connection_id"), table_name="espp_change_cache")
    op.drop_table("espp_change_cache")
