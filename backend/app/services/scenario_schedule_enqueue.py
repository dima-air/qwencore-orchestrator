"""
@file: scenario_schedule_enqueue.py
@description: Постановка запуска по расписанию через оркестратор (тикеты в orchestrator_runs + Redis).
@dependencies: scenario_orchestrator, scenario_schedule_payload
@created: 2026-04-13
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.scenario_run import ScenarioRun
from app.models.user import User
from app.services.scenario_orchestrator import orchestrator
from app.services.scenario_schedule_payload import validate_payload_to_model

logger = logging.getLogger(__name__)


def _count_active_runs_for_schedule(db: Session, schedule_id: uuid.UUID) -> int:
    q = (
        db.query(func.count())
        .select_from(ScenarioRun)
        .filter(
            ScenarioRun.scenario_schedule_id == schedule_id,
            ScenarioRun.status.in_(("queued", "running")),
        )
    )
    return int(q.scalar() or 0)


def _params_dict_from_body(body: Any) -> dict[str, Any]:
    if hasattr(body, "model_dump"):
        return body.model_dump(mode="json")  # type: ignore[no-any-return]
    return dict(body)  # type: ignore[arg-type]


def enqueue_scheduled_scenario_run(
    db: Session,
    *,
    user: User,
    scenario_slug: str,
    payload_template: dict[str, Any],
    schedule_id: uuid.UUID,
) -> tuple[str, uuid.UUID]:
    """
    Ставит сценарий через оркестратор (видно в UI оркестратора).
    Возвращает (celery_task_id, scenario_run_id).
    """
    slug = (scenario_slug or "").strip()
    body = validate_payload_to_model(db, slug, payload_template)
    params = _params_dict_from_body(body)
    resp = orchestrator.submit(
        db,
        user,
        scenario_slug=slug,
        params=params,
        execution_mode="auto",
        priority=5,
        schedule_id=schedule_id,
        ui_trigger="scheduled",
    )
    if resp.scenario_run_id is None:
        raise RuntimeError("orchestrator.submit не вернул scenario_run_id")
    return resp.celery_task_id, resp.scenario_run_id


def try_enqueue_schedule(
    db: Session,
    *,
    user: User,
    scenario_slug: str,
    payload_template: dict[str, Any],
    schedule_id: uuid.UUID,
    max_parallel_runs: int,
) -> tuple[bool, str | None]:
    """
    Учитывает max_parallel_runs. Возвращает (ok, error_message).
    ok=True если задача поставлена; при skip по параллелизме ok=False, error=None.
    """
    if max_parallel_runs < 1:
        return False, "max_parallel_runs < 1"
    active = _count_active_runs_for_schedule(db, schedule_id)
    if active >= max_parallel_runs:
        logger.info(
            "Расписание %s: пропуск — уже %s активных запусков (лимит %s)",
            schedule_id,
            active,
            max_parallel_runs,
        )
        return False, None
    try:
        enqueue_scheduled_scenario_run(
            db,
            user=user,
            scenario_slug=scenario_slug,
            payload_template=payload_template,
            schedule_id=schedule_id,
        )
    except Exception as e:  # noqa: BLE001
        logger.exception("enqueue schedule %s", schedule_id)
        return False, str(e)[:2000]
    return True, None
