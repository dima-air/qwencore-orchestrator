"""Таблицы модуля СЦО (sco_*).

@created: 2026-03-30
"""

from __future__ import annotations

from alembic import op

revision = "20260330_0008_sco_module"
down_revision = "20260329_0007_executor_personnel"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    from app.sco.models import (
        ScoAihitConnection,
        ScoDailyMetric,
        ScoGroupRegistry,
        ScoLlmProvider,
        ScoPromptTemplate,
        ScoQualityExtended,
        ScoQualityKpi,
        ScoSyncJob,
        ScoWeekPeriod,
        ScoWeeklySummary,
    )

    for tbl in (
        ScoAihitConnection.__table__,
        ScoWeekPeriod.__table__,
        ScoQualityKpi.__table__,
        ScoQualityExtended.__table__,
        ScoDailyMetric.__table__,
        ScoWeeklySummary.__table__,
        ScoGroupRegistry.__table__,
        ScoSyncJob.__table__,
        ScoLlmProvider.__table__,
        ScoPromptTemplate.__table__,
    ):
        tbl.create(bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    from app.sco.models import (
        ScoAihitConnection,
        ScoDailyMetric,
        ScoGroupRegistry,
        ScoLlmProvider,
        ScoPromptTemplate,
        ScoQualityExtended,
        ScoQualityKpi,
        ScoSyncJob,
        ScoWeekPeriod,
        ScoWeeklySummary,
    )

    for tbl in (
        ScoPromptTemplate.__table__,
        ScoLlmProvider.__table__,
        ScoSyncJob.__table__,
        ScoGroupRegistry.__table__,
        ScoWeeklySummary.__table__,
        ScoDailyMetric.__table__,
        ScoQualityExtended.__table__,
        ScoQualityKpi.__table__,
        ScoWeekPeriod.__table__,
        ScoAihitConnection.__table__,
    ):
        tbl.drop(bind, checkfirst=True)
