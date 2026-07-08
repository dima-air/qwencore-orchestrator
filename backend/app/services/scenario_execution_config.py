"""
@file: scenario_execution_config.py
@description: Чтение execution_config из ScenarioDefinition для dispatch / Celery.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.scenario_definition import ScenarioDefinition


def get_execution_config_for_slug(db: Session, slug: str) -> dict[str, Any] | None:
    row = db.query(ScenarioDefinition).filter_by(slug=slug, is_active=True).first()
    if not row or not row.execution_config:
        return None
    return row.execution_config if isinstance(row.execution_config, dict) else None


def get_execution_config_by_slug_sessionless(slug: str) -> dict[str, Any] | None:
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        return get_execution_config_for_slug(db, slug)
    finally:
        db.close()


def merge_apply_async_time_limits(
    base: dict[str, Any],
    execution_config: dict[str, Any] | None,
) -> dict[str, Any]:
    """Добавляет time_limit / soft_time_limit в kwargs для Celery apply_async."""
    out = dict(base)
    if not execution_config:
        return out
    to = execution_config.get("timeout_seconds")
    if isinstance(to, int) and to > 0:
        out["time_limit"] = to
        out["soft_time_limit"] = max(1, int(to * 0.95))
    return out


def resolve_queue_from_execution_config(
    scenario_type: str,
    default_browser_queue: str | None,
    execution_config: dict[str, Any] | None,
) -> str | None:
    """Очередь Celery: из execution_config.concurrency.queue или дефолт для browser."""
    if not execution_config:
        return default_browser_queue
    conc = execution_config.get("concurrency")
    if isinstance(conc, dict):
        q = (conc.get("queue") or "").strip()
        if q:
            return q
    return default_browser_queue
