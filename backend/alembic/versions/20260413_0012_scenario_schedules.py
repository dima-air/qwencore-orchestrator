"""Таблица scenario_schedules и связь scenario_runs.scenario_schedule_id.

@created: 2026-04-13
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20260413_0012_scenario_schedules"
down_revision = "20260410_0010_orch_sd"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "scenario_schedules",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scenario_slug", sa.String(length=100), nullable=False),
        sa.Column("scenario_definition_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("title", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default="1"),
        sa.Column("schedule_type", sa.String(length=16), nullable=False),
        sa.Column("cron_expr", sa.String(length=256), nullable=True),
        sa.Column("interval_seconds", sa.Integer(), nullable=True),
        sa.Column("run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("timezone", sa.String(length=64), nullable=False, server_default="UTC"),
        sa.Column("payload_template", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("max_parallel_runs", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["scenario_definition_id"],
            ["scenario_definitions.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_scenario_schedules_scenario_slug", "scenario_schedules", ["scenario_slug"])
    op.create_index(
        "ix_scenario_schedules_scenario_definition_id",
        "scenario_schedules",
        ["scenario_definition_id"],
    )
    op.create_index("ix_scenario_schedules_enabled", "scenario_schedules", ["enabled"])
    op.create_index("ix_scenario_schedules_schedule_type", "scenario_schedules", ["schedule_type"])
    op.create_index("ix_scenario_schedules_next_run_at", "scenario_schedules", ["next_run_at"])

    op.add_column(
        "scenario_runs",
        sa.Column("scenario_schedule_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_index(
        "ix_scenario_runs_scenario_schedule_id",
        "scenario_runs",
        ["scenario_schedule_id"],
    )
    op.create_foreign_key(
        "fk_scenario_runs_scenario_schedule_id",
        "scenario_runs",
        "scenario_schedules",
        ["scenario_schedule_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_scenario_runs_scenario_schedule_id", "scenario_runs", type_="foreignkey")
    op.drop_index("ix_scenario_runs_scenario_schedule_id", table_name="scenario_runs")
    op.drop_column("scenario_runs", "scenario_schedule_id")
    op.drop_table("scenario_schedules")
