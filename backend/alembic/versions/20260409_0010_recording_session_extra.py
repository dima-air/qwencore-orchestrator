"""Доп. поля recording_sessions: screenshots, total_steps, error_message, browser_pid.

@created: 2026-04-09
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20260409_0010_recording_session_extra"
down_revision = "20260331_0009_espp_change_cache"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("recording_sessions", sa.Column("screenshots", sa.JSON(), nullable=True))
    op.add_column(
        "recording_sessions",
        sa.Column("total_steps", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("recording_sessions", sa.Column("error_message", sa.Text(), nullable=True))
    op.add_column("recording_sessions", sa.Column("browser_pid", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("recording_sessions", "browser_pid")
    op.drop_column("recording_sessions", "error_message")
    op.drop_column("recording_sessions", "total_steps")
    op.drop_column("recording_sessions", "screenshots")
