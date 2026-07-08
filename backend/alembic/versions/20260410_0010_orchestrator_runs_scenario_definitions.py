"""orchestrator_runs и scenario_definitions (Robin / конструктор).

@created: 2026-04-10
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20260410_0010_orch_sd"
down_revision = "20260331_0009_espp_change_cache"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    names = set(insp.get_table_names())

    if "scenario_definitions" not in names:
        op.create_table(
            "scenario_definitions",
            sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("slug", sa.String(length=100), nullable=False),
            sa.Column("title", sa.String(length=255), nullable=False),
            sa.Column("description", sa.Text(), nullable=False),
            sa.Column("version", sa.String(length=20), nullable=False),
            sa.Column("scenario_type", sa.String(length=20), nullable=False),
            sa.Column("category", sa.String(length=50), nullable=False),
            sa.Column("source", sa.String(length=30), nullable=False),
            sa.Column("definition_json", sa.JSON(), nullable=True),
            sa.Column("compiled_python", sa.Text(), nullable=True),
            sa.Column("parameters_schema", sa.JSON(), nullable=True),
            sa.Column("ui_meta", sa.JSON(), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=False),
            sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_scenario_definitions_slug"), "scenario_definitions", ["slug"], unique=True)
        op.create_index(op.f("ix_scenario_definitions_category"), "scenario_definitions", ["category"], unique=False)
        op.create_index(op.f("ix_scenario_definitions_is_active"), "scenario_definitions", ["is_active"], unique=False)
        op.create_index(op.f("ix_scenario_definitions_created_at"), "scenario_definitions", ["created_at"], unique=False)

    if "orchestrator_runs" not in names:
        op.create_table(
            "orchestrator_runs",
            sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("ticket_id", sa.String(length=64), nullable=False),
            sa.Column("scenario_slug", sa.String(length=128), nullable=False),
            sa.Column("scenario_run_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("celery_task_id", sa.String(length=128), nullable=False),
            sa.Column("execution_mode", sa.String(length=16), nullable=False),
            sa.Column("priority", sa.Integer(), nullable=False),
            sa.Column("is_browser", sa.Boolean(), nullable=False),
            sa.Column("status", sa.String(length=16), nullable=False),
            sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("extra", sa.JSON(), nullable=True),
            sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["scenario_run_id"], ["scenario_runs.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_orchestrator_runs_ticket_id"), "orchestrator_runs", ["ticket_id"], unique=True)
        op.create_index(op.f("ix_orchestrator_runs_scenario_slug"), "orchestrator_runs", ["scenario_slug"], unique=False)
        op.create_index(op.f("ix_orchestrator_runs_scenario_run_id"), "orchestrator_runs", ["scenario_run_id"], unique=False)
        op.create_index(op.f("ix_orchestrator_runs_celery_task_id"), "orchestrator_runs", ["celery_task_id"], unique=False)
        op.create_index(op.f("ix_orchestrator_runs_status"), "orchestrator_runs", ["status"], unique=False)
        op.create_index(op.f("ix_orchestrator_runs_created_at"), "orchestrator_runs", ["created_at"], unique=False)


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    names = set(insp.get_table_names())
    if "orchestrator_runs" in names:
        op.drop_table("orchestrator_runs")
    if "scenario_definitions" in names:
        op.drop_index(op.f("ix_scenario_definitions_created_at"), table_name="scenario_definitions")
        op.drop_index(op.f("ix_scenario_definitions_is_active"), table_name="scenario_definitions")
        op.drop_index(op.f("ix_scenario_definitions_category"), table_name="scenario_definitions")
        op.drop_index(op.f("ix_scenario_definitions_slug"), table_name="scenario_definitions")
        op.drop_table("scenario_definitions")
