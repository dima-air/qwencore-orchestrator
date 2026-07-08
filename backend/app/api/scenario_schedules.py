"""
@file: scenario_schedules.py
@description: CRUD расписаний сценариев + run-now + preview next для cron.
@dependencies: FastAPI, scenario_schedule model, initial_next_run_at
@created: 2026-04-13
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.db.session import get_db
from app.models.scenario_schedule import ScenarioSchedule
from app.models.user import User
from app.schemas.scenario_schedule import (
    ScenarioScheduleCreate,
    ScenarioSchedulePreview,
    ScenarioScheduleRead,
    ScenarioScheduleUpdate,
)
from app.schemas.tasks import TaskStarted
from app.services.scenario_schedule_compute import preview_cron_next
from app.services.scenario_schedule_enqueue import enqueue_scheduled_scenario_run
from app.services.scenario_schedule_payload import validate_payload_to_model
from app.tasks.scenario_scheduler import initial_next_run_at

router = APIRouter(prefix="/admin/scenario-schedules", tags=["admin-scenario-schedules"])


@router.get("/cron-preview", response_model=ScenarioSchedulePreview)
def preview_cron(
    cron_expr: str = Query(..., min_length=1, max_length=256),
    timezone: str = Query("UTC", max_length=64),
    count: int = Query(5, ge=1, le=32),
    _user: User = Depends(require_admin),
) -> ScenarioSchedulePreview:
    try:
        runs = preview_cron_next(cron_expr, tz_name=timezone, count=count)
    except Exception as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(e)[:2000]) from e
    return ScenarioSchedulePreview(next_runs_utc=runs)


def _read_or_404(db: Session, sid: uuid.UUID) -> ScenarioSchedule:
    row = db.query(ScenarioSchedule).filter(ScenarioSchedule.id == sid).first()
    if not row:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Расписание не найдено")
    return row


@router.get("", response_model=list[ScenarioScheduleRead])
def list_schedules(
    db: Session = Depends(get_db),
    _user: User = Depends(require_admin),
    scenario_slug: str | None = None,
    enabled_only: bool | None = None,
) -> list[ScenarioSchedule]:
    q = db.query(ScenarioSchedule).order_by(ScenarioSchedule.created_at.desc())
    if scenario_slug:
        q = q.filter(ScenarioSchedule.scenario_slug == scenario_slug.strip())
    if enabled_only is True:
        q = q.filter(ScenarioSchedule.enabled.is_(True))
    return q.limit(500).all()


@router.post("", response_model=ScenarioScheduleRead, status_code=status.HTTP_201_CREATED)
def create_schedule(
    body: ScenarioScheduleCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> ScenarioSchedule:
    # валидация payload под сценарий
    validate_payload_to_model(db, body.scenario_slug, body.payload_template)
    sch = ScenarioSchedule(
        scenario_slug=body.scenario_slug.strip(),
        scenario_definition_id=body.scenario_definition_id,
        title=(body.title or "").strip(),
        enabled=body.enabled,
        schedule_type=body.schedule_type,
        cron_expr=(body.cron_expr or "").strip() or None,
        interval_seconds=body.interval_seconds,
        run_at=body.run_at,
        timezone=(body.timezone or "UTC").strip() or "UTC",
        payload_template=dict(body.payload_template or {}),
        max_parallel_runs=body.max_parallel_runs,
        created_by=user.id,
    )
    try:
        nxt = initial_next_run_at(sch)
    except ValueError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(e)) from e
    sch.next_run_at = nxt
    db.add(sch)
    db.commit()
    db.refresh(sch)
    return sch


@router.get("/{schedule_id}", response_model=ScenarioScheduleRead)
def get_schedule(
    schedule_id: uuid.UUID,
    db: Session = Depends(get_db),
    _user: User = Depends(require_admin),
) -> ScenarioSchedule:
    return _read_or_404(db, schedule_id)


@router.patch("/{schedule_id}", response_model=ScenarioScheduleRead)
def patch_schedule(
    schedule_id: uuid.UUID,
    body: ScenarioScheduleUpdate,
    db: Session = Depends(get_db),
    _user: User = Depends(require_admin),
) -> ScenarioSchedule:
    sch = _read_or_404(db, schedule_id)
    data = body.model_dump(exclude_unset=True)
    if "payload_template" in data and data["payload_template"] is not None:
        validate_payload_to_model(db, sch.scenario_slug, data["payload_template"])
    for k, v in data.items():
        setattr(sch, k, v)
    recompute_keys = frozenset(
        {"schedule_type", "cron_expr", "interval_seconds", "run_at", "timezone", "enabled"}
    )
    if not sch.enabled:
        sch.next_run_at = None
    elif recompute_keys & data.keys():
        try:
            sch.next_run_at = initial_next_run_at(sch)
        except ValueError as e:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(e)) from e
    sch.updated_at = datetime.now(UTC)
    db.commit()
    db.refresh(sch)
    return sch


@router.delete("/{schedule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_schedule(
    schedule_id: uuid.UUID,
    db: Session = Depends(get_db),
    _user: User = Depends(require_admin),
) -> None:
    sch = _read_or_404(db, schedule_id)
    db.delete(sch)
    db.commit()


@router.post("/{schedule_id}/run-now", response_model=TaskStarted)
def run_schedule_now(
    schedule_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> TaskStarted:
    sch = _read_or_404(db, schedule_id)
    try:
        tid, run_id = enqueue_scheduled_scenario_run(
            db,
            user=user,
            scenario_slug=sch.scenario_slug,
            payload_template=dict(sch.payload_template or {}),
            schedule_id=sch.id,
        )
    except Exception as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(e)[:2000]) from e
    if not tid:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Не удалось поставить задачу")
    return TaskStarted(task_id=tid, scenario_run_id=run_id, scenario_slug=sch.scenario_slug)
