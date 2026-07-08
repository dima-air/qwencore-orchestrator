"""index stored_files.created_at for retention cleanup

Revision ID: 20260326_0004
Revises: 20260325_0003
Create Date: 2026-03-26
"""

from __future__ import annotations

from alembic import op

revision = "20260326_0004"
down_revision = "20260325_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "ix_stored_files_created_at",
        "stored_files",
        ["created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_stored_files_created_at", table_name="stored_files")
