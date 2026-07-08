"""labor module + scenario_run scenario_type

@created: 2026-03-28
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20260328_0006"
down_revision = "20260327_0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "scenario_runs",
        sa.Column("scenario_type", sa.String(length=16), nullable=False, server_default="api"),
    )
    op.create_index(op.f("ix_scenario_runs_scenario_type"), "scenario_runs", ["scenario_type"], unique=False)

    op.create_table(
        "espp_connections",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("rest_base_url", sa.String(length=512), nullable=False),
        sa.Column("web_base_url", sa.String(length=512), nullable=False),
        sa.Column("rest_user_enc", sa.LargeBinary(), nullable=False),
        sa.Column("rest_password_enc", sa.LargeBinary(), nullable=False),
        sa.Column("default_view_query", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("verify_tls", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_espp_connections_name"), "espp_connections", ["name"], unique=True)

    op.create_table(
        "tnk_catalog_entries",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("catalog_type", sa.String(length=32), nullable=False),
        sa.Column("system_name", sa.String(length=256), nullable=True),
        sa.Column("system_type", sa.String(length=128), nullable=True),
        sa.Column("process_name", sa.String(length=512), nullable=False),
        sa.Column("subprocess_name", sa.String(length=512), nullable=False),
        sa.Column("work_kind", sa.String(length=512), nullable=False),
        sa.Column("tnk_name", sa.String(length=1024), nullable=False),
        sa.Column("assignment", sa.String(length=256), nullable=False),
        sa.Column("assignee_code_hint", sa.String(length=128), nullable=True),
        sa.Column("resolution", sa.String(length=512), nullable=True),
        sa.Column("short_description", sa.String(length=1024), nullable=True),
        sa.Column("full_description", sa.Text(), nullable=True),
        sa.Column("pack_quantity", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_tnk_catalog_subprocess_work",
        "tnk_catalog_entries",
        ["catalog_type", "subprocess_name", "work_kind"],
        unique=False,
    )

    op.create_table(
        "executors",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("display_name", sa.String(length=255), nullable=False),
        sa.Column("espp_login_enc", sa.LargeBinary(), nullable=False),
        sa.Column("espp_password_enc", sa.LargeBinary(), nullable=False),
        sa.Column("espp_assignee_code", sa.String(length=128), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_executors_display_name"), "executors", ["display_name"], unique=False)

    op.create_table(
        "labor_orders",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("espp_connection_id", sa.Uuid(), nullable=False),
        sa.Column("executor_id", sa.Uuid(), nullable=False),
        sa.Column("change_recordid", sa.String(length=128), nullable=False),
        sa.Column("subprocess_name", sa.String(length=512), nullable=False),
        sa.Column("work_kind", sa.String(length=512), nullable=False),
        sa.Column("tnk_catalog_entry_id", sa.Uuid(), nullable=True),
        sa.Column("result_log", sa.Text(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("external_order_id", sa.String(length=128), nullable=True),
        sa.Column("celery_task_id", sa.String(length=128), nullable=True),
        sa.ForeignKeyConstraint(["espp_connection_id"], ["espp_connections.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["executor_id"], ["executors.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tnk_catalog_entry_id"], ["tnk_catalog_entries.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_labor_orders_batch_id"), "labor_orders", ["batch_id"], unique=False)
    op.create_index(op.f("ix_labor_orders_status"), "labor_orders", ["status"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_labor_orders_status"), table_name="labor_orders")
    op.drop_index(op.f("ix_labor_orders_batch_id"), table_name="labor_orders")
    op.drop_table("labor_orders")
    op.drop_index(op.f("ix_executors_display_name"), table_name="executors")
    op.drop_table("executors")
    op.drop_index("ix_tnk_catalog_subprocess_work", table_name="tnk_catalog_entries")
    op.drop_table("tnk_catalog_entries")
    op.drop_index(op.f("ix_espp_connections_name"), table_name="espp_connections")
    op.drop_table("espp_connections")
    op.drop_index(op.f("ix_scenario_runs_scenario_type"), table_name="scenario_runs")
    op.drop_column("scenario_runs", "scenario_type")
