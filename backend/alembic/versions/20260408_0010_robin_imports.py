"""Таблицы robin_imports, scenario_definitions, recording_sessions — модуль расширенных сценариев v0.4+.

@created: 2026-04-08
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20260408_0010_robin_imports"
down_revision = "20260331_0009_espp_change_cache"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── scenario_definitions ──────────────────────────────────────────
    op.create_table(
        "scenario_definitions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("slug", sa.String(length=100), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("version", sa.String(length=20), nullable=False, server_default="1.0.0"),
        sa.Column("scenario_type", sa.String(length=20), nullable=False),
        sa.Column("category", sa.String(length=50), nullable=False, server_default="orchestrator"),
        sa.Column("source", sa.String(length=30), nullable=False, server_default="manual"),
        sa.Column("definition_json", sa.JSON(), nullable=True),
        sa.Column("compiled_python", sa.Text(), nullable=True),
        sa.Column("parameters_schema", sa.JSON(), nullable=True),
        sa.Column("ui_meta", sa.JSON(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug"),
    )
    op.create_index("ix_scenario_definitions_slug", "scenario_definitions", ["slug"])
    op.create_index("ix_scenario_definitions_category", "scenario_definitions", ["category"])
    op.create_index("ix_scenario_definitions_source", "scenario_definitions", ["source"])
    op.create_index("ix_scenario_definitions_is_active", "scenario_definitions", ["is_active"])
    op.create_index("ix_scenario_definitions_created_at", "scenario_definitions", ["created_at"])

    # ── robin_imports ─────────────────────────────────────────────────
    op.create_table(
        "robin_imports",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("source_filename", sa.String(length=255), nullable=False),
        sa.Column("source_format", sa.String(length=16), nullable=False),
        sa.Column("robot_type", sa.String(length=16), nullable=False, server_default="browser"),
        sa.Column("compatibility_score", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_actions", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("slug", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("generated_code", sa.Text(), nullable=True),
        sa.Column("parameters_schema", sa.JSON(), nullable=True),
        sa.Column("validation_report", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="validated"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_robin_imports_created_at", "robin_imports", ["created_at"])
    op.create_index("ix_robin_imports_slug", "robin_imports", ["slug"])

    # ── recording_sessions ────────────────────────────────────────────
    op.create_table(
        "recording_sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("session_id", sa.String(length=36), nullable=False),
        sa.Column("target_url", sa.String(length=500), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="recording"),
        sa.Column("mode", sa.String(length=20), nullable=False, server_default="both"),
        sa.Column("recorded_steps", sa.JSON(), nullable=True),
        sa.Column("page_analysis", sa.JSON(), nullable=True),
        sa.Column("generated_code", sa.Text(), nullable=True),
        sa.Column("suggested_schema", sa.JSON(), nullable=True),
        sa.Column("saved_scenario_id", sa.Uuid(), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("stopped_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["saved_scenario_id"], ["scenario_definitions.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("session_id"),
    )
    op.create_index("ix_recording_sessions_session_id", "recording_sessions", ["session_id"])
    op.create_index("ix_recording_sessions_status", "recording_sessions", ["status"])


def downgrade() -> None:
    op.drop_index("ix_recording_sessions_status", table_name="recording_sessions")
    op.drop_index("ix_recording_sessions_session_id", table_name="recording_sessions")
    op.drop_table("recording_sessions")
    op.drop_index("ix_robin_imports_slug", table_name="robin_imports")
    op.drop_index("ix_robin_imports_created_at", table_name="robin_imports")
    op.drop_table("robin_imports")
    op.drop_index("ix_scenario_definitions_created_at", table_name="scenario_definitions")
    op.drop_index("ix_scenario_definitions_is_active", table_name="scenario_definitions")
    op.drop_index("ix_scenario_definitions_source", table_name="scenario_definitions")
    op.drop_index("ix_scenario_definitions_category", table_name="scenario_definitions")
    op.drop_index("ix_scenario_definitions_slug", table_name="scenario_definitions")
    op.drop_table("scenario_definitions")
