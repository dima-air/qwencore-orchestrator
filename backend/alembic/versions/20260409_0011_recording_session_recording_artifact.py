"""recording_sessions: JSON артефакта записи v2.

@created: 2026-04-09
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20260409_0011_recording_session_recording_artifact"
down_revision = "20260409_0010_recording_session_saved_scenario_slug"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "recording_sessions",
        sa.Column("recording_artifact", sa.JSON(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("recording_sessions", "recording_artifact")
