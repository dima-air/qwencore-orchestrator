"""
@file: scenario_runs.py
@description: Просмотр журнала запусков сценариев (аудит).
@created: 2026-03-23
"""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import require_admin
from app.db.session import get_db
from app.models.scenario_run import ScenarioRun
from app.models.user import User
from app.schemas.scenario_runs import ScenarioRunListItem, ScenarioRunListResponse

router = APIRouter(prefix="/scenario-runs", tags=["scenario-runs"])


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


@router.get("", response_model=ScenarioRunListResponse)
def list_scenario_runs(
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    slug: str | None = Query(None, description="Фильтр по slug сценария"),
    scenario_type: str | None = Query(None, description="api | browser"),
) -> ScenarioRunListResponse:
    count_stmt = select(func.count()).select_from(ScenarioRun)
    stmt = select(ScenarioRun)
    if slug:
        count_stmt = count_stmt.where(ScenarioRun.scenario_slug == slug)
        stmt = stmt.where(ScenarioRun.scenario_slug == slug)
    if scenario_type:
        count_stmt = count_stmt.where(ScenarioRun.scenario_type == scenario_type)
        stmt = stmt.where(ScenarioRun.scenario_type == scenario_type)
    total = int(db.scalar(count_stmt) or 0)
    stmt = (
        stmt.options(joinedload(ScenarioRun.user), joinedload(ScenarioRun.sdo_connection))
        .order_by(ScenarioRun.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    rows = db.scalars(stmt).unique().all()
    items: list[ScenarioRunListItem] = []
    for r in rows:
        items.append(
            ScenarioRunListItem(
                id=r.id,
                created_at=_ensure_utc(r.created_at),
                finished_at=_ensure_utc(r.finished_at),
                scenario_slug=r.scenario_slug,
                scenario_type=r.scenario_type,
                trigger=r.trigger,
                celery_task_id=r.celery_task_id,
                status=r.status,
                duration_ms=r.duration_ms,
                parameters_summary=r.parameters_summary,
                result_summary=r.result_summary,
                error_message=r.error_message,
                user_login=r.user.login if r.user else None,
                sdo_connection_name=r.sdo_connection.name if r.sdo_connection else None,
            )
        )
    return ScenarioRunListResponse(items=items, total=total)
