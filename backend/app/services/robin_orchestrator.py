"""
@file: robin_orchestrator.py
@description: Точка входа дорожной карты v0.5 — health оркестратора, обёртка над ScenarioOrchestrator.
@dependencies: scenario_orchestrator, app_settings_service
@created: 2026-04-10
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.scenario_run import ScenarioRun
from app.services.app_settings_service import get_int_setting
from app.services.scenario_orchestrator import orchestrator


def resolve_orchestrator_queue_sla_seconds(db: Session) -> int:
    """Эффективный порог SLA (сек): БД `orchestrator.queue_sla_sec` или env `orchestrator_queue_sla_seconds`."""
    base = int(get_settings().orchestrator_queue_sla_seconds)
    v = int(get_int_setting(db, "orchestrator.queue_sla_sec", base))
    return max(30, min(86400, v))


def count_orchestrator_queued_over_sla(db: Session, sla_seconds: int) -> int:
    """Запуски оркестратора в `queued` дольше sla_seconds с момента created_at."""
    cutoff = datetime.now(UTC) - timedelta(seconds=int(sla_seconds))
    n = (
        db.query(func.count(ScenarioRun.id))
        .filter(
            ScenarioRun.trigger == "orchestrator",
            ScenarioRun.status == "queued",
            ScenarioRun.created_at.isnot(None),
            ScenarioRun.created_at < cutoff,
        )
        .scalar()
    )
    return int(n or 0)


def orchestrator_health_snapshot() -> dict[str, Any]:
    """Redis + глубина очереди browser-сценариев (для /api/orchestrator/health)."""
    depth = orchestrator.get_queue_depth()
    return {
        "redis_ok": orchestrator.redis_available(),
        **depth.model_dump(),
    }
