"""USS v3.0: поля scenario_definitions и scenario_runs.

@created: 2026-04-14
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20260414_0013_uss"
down_revision = "20260413_0012_scenario_schedules"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "scenario_definitions",
        sa.Column("execution_config", sa.JSON(), nullable=True),
    )
    op.add_column(
        "scenario_definitions",
        sa.Column("connection_requirements", sa.JSON(), nullable=True),
    )
    op.add_column(
        "scenario_definitions",
        sa.Column("security_policy", sa.JSON(), nullable=True),
    )
    op.add_column(
        "scenario_definitions",
        sa.Column("compatibility_spec", sa.JSON(), nullable=True),
    )
    op.add_column(
        "scenario_definitions",
        sa.Column("artifacts_spec", sa.JSON(), nullable=True),
    )
    op.add_column(
        "scenario_runs",
        sa.Column("connections_used", sa.JSON(), nullable=True),
    )
    op.add_column(
        "scenario_runs",
        sa.Column("artifacts", sa.JSON(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("scenario_runs", "artifacts")
    op.drop_column("scenario_runs", "connections_used")
    op.drop_column("scenario_definitions", "artifacts_spec")
    op.drop_column("scenario_definitions", "compatibility_spec")
    op.drop_column("scenario_definitions", "security_policy")
    op.drop_column("scenario_definitions", "connection_requirements")
    op.drop_column("scenario_definitions", "execution_config")
