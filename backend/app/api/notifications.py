"""
@file: notifications.py
@description: API ленты уведомлений (агрегация из scenario_runs).
@created: 2026-04-09
"""

from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.notification_read import NotificationRead, NotificationReadCursor
from app.models.scenario_run import ScenarioRun
from app.models.user import User
from app.schemas.notifications import NotificationAck, NotificationListItem, NotificationListResponse

router = APIRouter(prefix="/notifications", tags=["notifications"])
QUEUED_WARNING_MINUTES = 10


def _ensure_utc(dt: datetime | None) -> datetime:
    if dt is None:
        return datetime.now(UTC)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


def _ensure_utc_nullable(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


def _notification_kind(run: ScenarioRun) -> str:
    if run.trigger == "orchestrator":
        return "orchestrator"
    return "scenario"


def _queued_wait_minutes(run: ScenarioRun, *, now: datetime) -> int | None:
    st = (run.status or "").lower()
    if st != "queued":
        return None
    created_at = _ensure_utc_nullable(run.created_at)
    if created_at is None:
        return None
    waited_sec = max(0, int((now - created_at).total_seconds()))
    return waited_sec // 60


def _notification_severity(run: ScenarioRun, *, now: datetime) -> str:
    waited_min = _queued_wait_minutes(run, now=now)
    if waited_min is not None and waited_min >= QUEUED_WARNING_MINUTES:
        return "warning"
    st = (run.status or "").lower()
    if st in {"failed", "failure", "error", "enqueue_failed"}:
        return "error"
    if st in {"cancelled", "canceled", "revoked"}:
        return "warning"
    if st in {"success", "completed", "done"}:
        return "success"
    return "info"


def _is_sla_overdue(run: ScenarioRun, *, now: datetime) -> bool:
    waited_min = _queued_wait_minutes(run, now=now)
    return waited_min is not None and waited_min >= QUEUED_WARNING_MINUTES


def _notification_title(run: ScenarioRun, *, now: datetime) -> str:
    if _is_sla_overdue(run, now=now):
        return f"Сценарий долго в очереди: {run.scenario_slug}"
    st = (run.status or "").lower()
    if st == "queued":
        return f"Сценарий поставлен в очередь: {run.scenario_slug}"
    if st == "running":
        return f"Сценарий выполняется: {run.scenario_slug}"
    if st in {"success", "completed", "done"}:
        return f"Сценарий завершён успешно: {run.scenario_slug}"
    if st in {"cancelled", "canceled", "revoked"}:
        return f"Сценарий отменён: {run.scenario_slug}"
    return f"Сценарий завершён с ошибкой: {run.scenario_slug}"


def _notification_message(run: ScenarioRun, *, now: datetime) -> str | None:
    waited_min = _queued_wait_minutes(run, now=now)
    if waited_min is not None and _is_sla_overdue(run, now=now):
        base = f"Ожидание в очереди: {waited_min} мин"
        if run.celery_task_id:
            return f"{base} · task_id: {run.celery_task_id}"
        return base
    if run.error_message:
        return str(run.error_message)
    if isinstance(run.result_summary, dict):
        msg = run.result_summary.get("message")
        if isinstance(msg, str) and msg.strip():
            return msg.strip()
    if run.celery_task_id:
        return f"task_id: {run.celery_task_id}"
    return None


@router.get("", response_model=NotificationListResponse)
def list_notifications(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    kind: Literal["scenario", "orchestrator"] | None = Query(None),
    severity: Literal["info", "success", "warning", "error"] | None = Query(None),
    unread_only: bool = Query(False),
    sla_overdue_only: bool = Query(False),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> NotificationListResponse:
    stmt = select(ScenarioRun)

    if user.role != "admin":
        stmt = stmt.where(ScenarioRun.user_id == user.id)

    if kind == "orchestrator":
        stmt = stmt.where(ScenarioRun.trigger == "orchestrator")
    elif kind == "scenario":
        stmt = stmt.where(ScenarioRun.trigger != "orchestrator")

    runs = db.scalars(stmt.order_by(ScenarioRun.created_at.desc(), ScenarioRun.id.desc())).unique().all()
    read_cursor = db.get(NotificationReadCursor, user.id)
    read_all_before = _ensure_utc_nullable(read_cursor.read_all_before) if read_cursor else None
    notif_ids = [f"scenario-run:{r.id}" for r in runs]
    read_ids = set(
        db.scalars(
            select(NotificationRead.notification_id).where(
                NotificationRead.user_id == user.id,
                NotificationRead.notification_id.in_(notif_ids),
            )
        ).all()
    )
    items: list[NotificationListItem] = []
    now = datetime.now(UTC)
    for r in runs:
        nid = f"scenario-run:{r.id}"
        created_at = _ensure_utc(r.created_at)
        is_read = (nid in read_ids) or (read_all_before is not None and created_at <= read_all_before)
        is_sla_overdue = _is_sla_overdue(r, now=now)
        if sla_overdue_only and not is_sla_overdue:
            continue
        item_severity = _notification_severity(r, now=now)
        if severity is not None and item_severity != severity:
            continue
        if unread_only and is_read:
            continue
        items.append(
            NotificationListItem(
                id=nid,
                source_id=r.id,
                kind=_notification_kind(r),  # type: ignore[arg-type]
                severity=item_severity,  # type: ignore[arg-type]
                title=_notification_title(r, now=now),
                message=_notification_message(r, now=now),
                created_at=created_at,
                read=is_read,
                to="/scenario-runs",
            )
        )
    total = len(items)
    paged = items[offset : offset + limit]
    return NotificationListResponse(items=paged, total=total)


@router.post("/{notification_id}/read", response_model=NotificationAck)
def mark_notification_read(
    notification_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> NotificationAck:
    mark = db.get(NotificationRead, {"user_id": user.id, "notification_id": notification_id})
    if mark is None:
        db.add(NotificationRead(user_id=user.id, notification_id=notification_id))
        db.commit()
    return NotificationAck(ok=True)


@router.post("/read-all", response_model=NotificationAck)
def mark_notifications_read_all(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> NotificationAck:
    now = datetime.now(UTC)
    cursor = db.get(NotificationReadCursor, user.id)
    if cursor is None:
        db.add(NotificationReadCursor(user_id=user.id, read_all_before=now))
    else:
        cursor.read_all_before = now
    db.commit()
    return NotificationAck(ok=True)
