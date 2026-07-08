"""recording_sessions: slug/title сохранённого сценария.

@created: 2026-04-09
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20260409_0010_recording_session_saved_scenario_slug"
down_revision = "20260331_0009_espp_change_cache"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "recording_sessions",
        sa.Column("saved_scenario_slug", sa.String(length=100), nullable=True),
    )
    op.add_column(
        "recording_sessions",
        sa.Column("saved_scenario_title", sa.String(length=255), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("recording_sessions", "saved_scenario_title")
    op.drop_column("recording_sessions", "saved_scenario_slug")
