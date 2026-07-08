"""Слияние параллельных веток миграций после 20260331_0009_espp_change_cache.

@file: 20260410_0012_merge_heads_after_espp_branches.py
@description: Пустая merge-ревизия; единственная head для alembic upgrade head.
@dependencies: alembic
@created: 2026-04-10
"""

from __future__ import annotations

revision = "20260410_0012_merge_heads_after_espp_branches"
down_revision = (
    "20260408_0010_audit_log",
    "20260408_0010_robin_imports",
    "20260409_0010_notification_reads",
    "20260409_0010_recording_session_extra",
    "20260410_0010_orch_sd",
    "20260409_0011_recording_session_recording_artifact",
)
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
