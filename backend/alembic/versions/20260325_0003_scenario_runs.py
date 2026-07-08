"""scenario_runs audit log

Revision ID: 20260325_0003
Revises: 20260324_0002
Create Date: 2026-03-25

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20260325_0003"
down_revision: Union[str, None] = "20260324_0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "scenario_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("scenario_slug", sa.String(length=64), nullable=False),
        sa.Column("sdo_connection_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("trigger", sa.String(length=16), nullable=False),
        sa.Column("celery_task_id", sa.String(length=128), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("parameters_summary", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("result_summary", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["sdo_connection_id"], ["sdo_connections.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_scenario_runs_created_at"), "scenario_runs", ["created_at"], unique=False)
    op.create_index(op.f("ix_scenario_runs_scenario_slug"), "scenario_runs", ["scenario_slug"], unique=False)
    op.create_index(op.f("ix_scenario_runs_celery_task_id"), "scenario_runs", ["celery_task_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_scenario_runs_celery_task_id"), table_name="scenario_runs")
    op.drop_index(op.f("ix_scenario_runs_scenario_slug"), table_name="scenario_runs")
    op.drop_index(op.f("ix_scenario_runs_created_at"), table_name="scenario_runs")
    op.drop_table("scenario_runs")
