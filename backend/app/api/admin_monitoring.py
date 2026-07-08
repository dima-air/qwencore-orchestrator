"""
@file: admin_monitoring.py
@description: Админ-мониторинг: онлайн, посещения, график, Celery, очистка логов.
@created: 2026-03-27
"""

from __future__ import annotations

import logging
import uuid
from calendar import monthrange
from collections import Counter
from datetime import UTC, datetime, timedelta
from typing import Any

from celery.result import AsyncResult
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.api.deps import require_admin
from app.celery_app import celery_app
from app.constants.monitoring import ONLINE_TIMEOUT_MINUTES
from app.db.session import get_db
from app.models.scenario_run import ScenarioRun
from app.models.user import User
from app.models.user_visit_session import UserVisitSession

router = APIRouter(prefix="/admin/monitoring", tags=["admin-monitoring"])
logger = logging.getLogger(__name__)


def _ensure_utc(dt: datetime) -> datetime:
    """Naive datetime из SQLite → UTC-aware для корректного ISO 8601 (+00:00)."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


def _display_name(u: User) -> str:
    return (u.full_name or u.email or u.login or "").strip() or str(u.id)


class OnlineSummaryRow(BaseModel):
    role: str
    label: str
    count: int


class OnlineItem(BaseModel):
    id: str
    user_id: str = Field(serialization_alias="userId")
    display_name: str | None = Field(serialization_alias="displayName")
    email: str | None
    role: str
    login_at: str = Field(serialization_alias="loginAt")
    last_activity_at: str = Field(serialization_alias="lastActivityAt")
    ip: str | None = Field(serialization_alias="ipAddress")

    model_config = {"populate_by_name": True}


class OnlineResponse(BaseModel):
    summary: list[OnlineSummaryRow]
    items: list[OnlineItem]
    pagination: dict[str, int]


class VisitRow(BaseModel):
    user_id: str = Field(serialization_alias="userId")
    display_name: str = Field(serialization_alias="displayName")
    email: str
    visits_count: int = Field(serialization_alias="visitsCount")

    model_config = {"populate_by_name": True}


class VisitsResponse(BaseModel):
    period: dict[str, str]
    items: list[VisitRow]
    pagination: dict[str, int]


class ChartDay(BaseModel):
    day: int
    unique_visitors: int = Field(serialization_alias="uniqueVisitors")

    model_config = {"populate_by_name": True}


class ChartResponse(BaseModel):
    year: int
    month: int
    data: list[ChartDay]


class ClearVisitsBody(BaseModel):
    older_than_days: int | None = Field(default=None, alias="olderThanDays")

    model_config = {"populate_by_name": True}


def _celery_progress_fields(task_id: str | None) -> tuple[int | None, str | None]:
    """Процент и подпись из result backend (meta при PROGRESS)."""
    if not task_id:
        return None, None
    st_seen: str | None = None
    try:
        ar = AsyncResult(task_id, app=celery_app)
        st = ar.state
        st_seen = st
        if st == "PROGRESS":
            meta = ar.info if isinstance(ar.info, dict) else {}
            pct = max(0, min(100, int(meta.get("pct", 0))))
            msg = (str(meta.get("message", "")).strip() or None)[:400]
            return pct, msg
        if st == "SUCCESS":
            return 100, None
        if st == "PENDING":
            return 0, "В очереди…"
        if st == "STARTED":
            return 0, "Старт (worker)…"
        if st == "FAILURE":
            return None, "Ошибка (см. журнал сценария)"
    except Exception:
        logger.debug("Не удалось прочитать прогресс Celery для %s", task_id, exc_info=True)
    return None, None


class ActiveScenarioRunItem(BaseModel):
    id: uuid.UUID
    created_at: datetime
    scenario_slug: str
    scenario_type: str = "api"
    trigger: str
    status: str
    celery_task_id: str | None = None
    celery_progress_pct: int | None = Field(
        default=None,
        description="Прогресс из Celery (PROGRESS.meta.pct), 100 при SUCCESS",
    )
    celery_progress_message: str | None = Field(
        default=None,
        description="Сообщение из meta или состояние задачи",
    )
    user_login: str | None = None
    sdo_connection_name: str | None = None
    elapsed_seconds: int = Field(ge=0, description="Секунд с момента создания записи")


class ActiveScenarioRunsResponse(BaseModel):
    items: list[ActiveScenarioRunItem]


ROLE_LABELS: dict[str, str] = {
    "admin": "Администратор",
}


@router.get("/online", response_model=OnlineResponse)
def monitoring_online(
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
    search: str = Query("", max_length=200),
    role_filter: str = Query("", alias="role", max_length=32),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=5, le=200),
) -> OnlineResponse:
    cutoff = datetime.now(UTC) - timedelta(minutes=ONLINE_TIMEOUT_MINUTES)
    q = (
        db.query(UserVisitSession)
        .join(User, UserVisitSession.user_id == User.id)
        .filter(
            UserVisitSession.logout_at.is_(None),
            UserVisitSession.last_activity_at >= cutoff,
        )
        .order_by(UserVisitSession.last_activity_at.desc())
    )
    sessions = q.limit(500).all()
    by_role: Counter[str] = Counter()
    for s in sessions:
        by_role[s.user.role] += 1
    summary = [
        OnlineSummaryRow(role=code, label=ROLE_LABELS.get(code, code), count=by_role[code])
        for code in sorted(by_role.keys())
    ]
    items_raw: list[OnlineItem] = []
    for s in sessions:
        u = s.user
        items_raw.append(
            OnlineItem(
                id=str(s.id),
                user_id=str(u.id),
                display_name=_display_name(u) or None,
                email=u.email,
                role=u.role,
                login_at=_ensure_utc(s.login_at).isoformat(),
                last_activity_at=_ensure_utc(s.last_activity_at).isoformat(),
                ip=s.ip,
            )
        )
    if search.strip():
        qstr = search.strip().lower()
        items_raw = [
            x
            for x in items_raw
            if qstr in (x.display_name or "").lower() or qstr in (x.email or "").lower()
        ]
    if role_filter:
        items_raw = [x for x in items_raw if x.role == role_filter]
    total = len(items_raw)
    offset = (page - 1) * limit
    page_items = items_raw[offset : offset + limit]
    return OnlineResponse(
        summary=summary,
        items=page_items,
        pagination={"page": page, "limit": limit, "total": total},
    )


def _parse_date(s: str | None, default: datetime) -> datetime:
    if not s:
        return default
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.replace(tzinfo=UTC)
        return d
    except ValueError:
        return default


@router.get("/visits", response_model=VisitsResponse)
def monitoring_visits(
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
    date_from: str | None = Query(None, alias="dateFrom"),
    date_to: str | None = Query(None, alias="dateTo"),
    search: str = Query("", max_length=200),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=5, le=200),
) -> VisitsResponse:
    now = datetime.now(UTC)
    df = _parse_date(date_from, now - timedelta(days=30))
    dt = _parse_date(date_to, now)
    rows = (
        db.query(UserVisitSession.user_id, func.count(UserVisitSession.id))
        .filter(UserVisitSession.login_at >= df, UserVisitSession.login_at <= dt)
        .group_by(UserVisitSession.user_id)
        .all()
    )
    user_ids = [r[0] for r in rows]
    counts = {r[0]: r[1] for r in rows}
    users_map: dict[Any, User] = {}
    if user_ids:
        for u in db.query(User).filter(User.id.in_(user_ids)).all():
            users_map[u.id] = u
    visit_rows: list[VisitRow] = []
    for uid in user_ids:
        u = users_map.get(uid)
        display = _display_name(u) if u else str(uid)
        em = u.email if u else ""
        visit_rows.append(
            VisitRow(
                user_id=str(uid),
                display_name=display,
                email=em or "",
                visits_count=counts[uid],
            )
        )
    if search.strip():
        qstr = search.strip().lower()
        visit_rows = [
            r
            for r in visit_rows
            if qstr in r.display_name.lower() or qstr in r.email.lower()
        ]
    visit_rows.sort(key=lambda r: r.visits_count, reverse=True)
    total = len(visit_rows)
    offset = (page - 1) * limit
    sliced = visit_rows[offset : offset + limit]
    return VisitsResponse(
        period={"dateFrom": df.isoformat(), "dateTo": dt.isoformat()},
        items=sliced,
        pagination={"page": page, "limit": limit, "total": total},
    )


@router.get("/visits/chart", response_model=ChartResponse)
def monitoring_visits_chart(
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
    year: int = Query(..., ge=2000, le=2100),
    month: int = Query(..., ge=1, le=12),
) -> ChartResponse:
    _, last_day = monthrange(year, month)
    start = datetime(year, month, 1, tzinfo=UTC)
    end = datetime(year, month, last_day, 23, 59, 59, tzinfo=UTC)
    sessions = (
        db.query(UserVisitSession)
        .filter(UserVisitSession.login_at >= start, UserVisitSession.login_at <= end)
        .all()
    )
    by_day: dict[int, set[Any]] = {d: set() for d in range(1, last_day + 1)}
    for s in sessions:
        day = s.login_at.astimezone(UTC).day
        if 1 <= day <= last_day:
            by_day[day].add(s.user_id)
    data = [ChartDay(day=d, unique_visitors=len(by_day[d])) for d in range(1, last_day + 1)]
    return ChartResponse(year=year, month=month, data=data)


@router.post("/visits/clear")
def monitoring_visits_clear(
    body: ClearVisitsBody | None = None,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    q = db.query(UserVisitSession)
    days = body.older_than_days if body else None
    if isinstance(days, int) and days > 0:
        cutoff = datetime.now(UTC) - timedelta(days=days)
        q = q.filter(UserVisitSession.login_at < cutoff)
    deleted = q.delete(synchronize_session=False)
    db.commit()
    return {"deleted": deleted}


@router.get("/scenario-runs/active", response_model=ActiveScenarioRunsResponse)
def monitoring_scenario_runs_active(
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ActiveScenarioRunsResponse:
    """Запуски сценариев без finished_at (очередь Celery / выполняется)."""
    now = datetime.now(UTC)
    rows = (
        db.query(ScenarioRun)
        .options(joinedload(ScenarioRun.user), joinedload(ScenarioRun.sdo_connection))
        .filter(ScenarioRun.finished_at.is_(None))
        .order_by(ScenarioRun.created_at.desc())
        .limit(50)
        .all()
    )
    items: list[ActiveScenarioRunItem] = []
    for r in rows:
        created = r.created_at
        if created.tzinfo is None:
            created = created.replace(tzinfo=UTC)
        elapsed = max(0, int((now - created).total_seconds()))
        u = r.user
        user_login = None
        if u is not None:
            user_login = (u.login or u.email or str(u.id))[:200]
        conn_name = None
        if r.sdo_connection is not None:
            conn_name = (r.sdo_connection.name or "")[:200] or None
        pct, prog_msg = _celery_progress_fields(r.celery_task_id)
        items.append(
            ActiveScenarioRunItem(
                id=r.id,
                created_at=created,
                scenario_slug=r.scenario_slug,
                scenario_type=r.scenario_type or "api",
                trigger=r.trigger,
                status=r.status,
                celery_task_id=r.celery_task_id,
                celery_progress_pct=pct,
                celery_progress_message=prog_msg,
                user_login=user_login,
                sdo_connection_name=conn_name,
                elapsed_seconds=elapsed,
            )
        )
    return ActiveScenarioRunsResponse(items=items)


@router.post("/scenario-runs/{run_id}/cancel")
def monitoring_scenario_run_cancel(
    run_id: uuid.UUID,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Отменяет Celery-задачу (revoke + terminate) и помечает запись как cancelled."""
    run = db.query(ScenarioRun).filter(ScenarioRun.id == run_id).first()
    if not run:
        raise HTTPException(404, detail="Запуск не найден")
    if run.celery_task_id:
        try:
            celery_app.control.revoke(run.celery_task_id, terminate=True, signal="SIGTERM")
        except Exception:
            logger.warning("revoke не удался для %s", run.celery_task_id, exc_info=True)
    if run.finished_at is None:
        run.status = "cancelled"
        run.finished_at = datetime.now(UTC)
        run.error_message = "Отменено администратором"
        db.commit()
    return {"status": "cancelled"}


@router.post("/scenario-runs/cancel-all")
def monitoring_scenario_runs_cancel_all(
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    """Отменяет все незавершённые запуски сценариев."""
    rows = db.query(ScenarioRun).filter(ScenarioRun.finished_at.is_(None)).all()
    now = datetime.now(UTC)
    cancelled = 0
    for r in rows:
        if r.celery_task_id:
            try:
                celery_app.control.revoke(r.celery_task_id, terminate=True, signal="SIGTERM")
            except Exception:
                pass
        r.status = "cancelled"
        r.finished_at = now
        r.error_message = "Отменено администратором (массовая отмена)"
        cancelled += 1
    db.commit()
    return {"cancelled": cancelled}


@router.delete("/scenario-runs/{run_id}")
def monitoring_scenario_run_delete(
    run_id: uuid.UUID,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Удаляет запись запуска (при необходимости сначала отменяет Celery-задачу)."""
    run = db.query(ScenarioRun).filter(ScenarioRun.id == run_id).first()
    if not run:
        raise HTTPException(404, detail="Запуск не найден")
    if run.celery_task_id and run.finished_at is None:
        try:
            celery_app.control.revoke(run.celery_task_id, terminate=True, signal="SIGTERM")
        except Exception:
            pass
    db.delete(run)
    db.commit()
    return {"status": "deleted"}


@router.get("/tasks")
def monitoring_tasks(_: User = Depends(require_admin)) -> dict[str, list[dict[str, Any]]]:
    items: list[dict[str, Any]] = []
    try:
        insp = celery_app.control.inspect(timeout=1.0)
        if not insp:
            return {"items": []}
        active = insp.active() or {}
        for worker, tasks in active.items():
            for t in tasks:
                items.append(
                    {
                        "id": t.get("id"),
                        "name": t.get("name"),
                        "worker": worker,
                        "detail": (str(t.get("args", ""))[:200] or None),
                    }
                )
    except Exception as exc:
        logger.warning("Celery inspect недоступен: %s", exc)
        return {"items": []}
    return {"items": items}


class OrchestratorStats(BaseModel):
    """Агрегированная статистика оркестратора из БД."""

    total_runs: int
    running: int
    queued: int
    success: int
    failed: int
    cancelled: int
    avg_duration_seconds: float | None
    scenarios_today: int
    scenarios_last_7d: int


@router.get("/orchestrator-stats", response_model=OrchestratorStats)
def monitoring_orchestrator_stats(
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> OrchestratorStats:
    """
    Сводная статистика оркестратора: счётчики по статусам,
    среднее время выполнения, активность за сегодня и неделю.
    """
    now = datetime.now(UTC)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week_start = today_start - timedelta(days=6)

    orch = ScenarioRun.trigger == "orchestrator"

    status_counts: dict[str, int] = {}
    rows = (
        db.query(ScenarioRun.status, func.count(ScenarioRun.id))
        .filter(orch)
        .group_by(ScenarioRun.status)
        .all()
    )
    for status, cnt in rows:
        status_counts[status] = cnt

    avg_duration: float | None = None
    raw_avg = (
        db.query(func.avg(ScenarioRun.duration_ms / 1000.0))
        .filter(
            orch,
            ScenarioRun.status == "success",
            ScenarioRun.duration_ms.isnot(None),
        )
        .scalar()
    )
    if raw_avg is not None:
        avg_duration = float(raw_avg)

    today_count = (
        db.query(func.count(ScenarioRun.id))
        .filter(orch, ScenarioRun.created_at >= today_start)
        .scalar()
        or 0
    )
    week_count = (
        db.query(func.count(ScenarioRun.id))
        .filter(orch, ScenarioRun.created_at >= week_start)
        .scalar()
        or 0
    )

    return OrchestratorStats(
        total_runs=sum(status_counts.values()),
        running=status_counts.get("running", 0),
        queued=status_counts.get("queued", 0),
        success=status_counts.get("success", 0),
        failed=status_counts.get("failure", 0) + status_counts.get("failed", 0),
        cancelled=status_counts.get("cancelled", 0),
        avg_duration_seconds=avg_duration,
        scenarios_today=today_count,
        scenarios_last_7d=week_count,
    )
