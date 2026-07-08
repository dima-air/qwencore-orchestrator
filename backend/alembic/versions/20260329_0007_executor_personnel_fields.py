"""Исполнители: ID из Excel и пол (карточка физлица).

@created: 2026-03-29
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20260329_0007_executor_personnel"
down_revision = "20260328_0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "executors",
        sa.Column("source_personnel_id", sa.String(length=128), nullable=True),
    )
    op.add_column("executors", sa.Column("gender", sa.String(length=8), nullable=True))
    op.create_index(
        "ix_executors_source_personnel_id",
        "executors",
        ["source_personnel_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_executors_source_personnel_id", table_name="executors")
    op.drop_column("executors", "gender")
    op.drop_column("executors", "source_personnel_id")
