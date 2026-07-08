"""
@file: scenario_scheduler.py
@description: Celery Beat poller — выбор due-расписаний и постановка в очередь запусков.
@dependencies: celery_app, scenario_schedule_enqueue, scenario_schedule_compute
@created: 2026-04-13
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.celery_app import celery_app
from app.db.session import SessionLocal
from app.models.scenario_schedule import ScenarioSchedule
from app.models.user import User
from app.services.scenario_schedule_compute import (
    compute_next_cron,
    compute_next_interval,
    resolve_tz,
)
from app.services.scenario_schedule_enqueue import try_enqueue_schedule

logger = logging.getLogger(__name__)

try:
    from app.monitoring.metrics import (  # noqa: PLC0415
        due_schedules_queue_depth,
        scheduled_jobs_failed,
        scheduled_jobs_total,
        schedule_lag_seconds,
    )

    _METRICS = True
except ImportError:
    _METRICS = False


def _user_for_schedule(db: Session, sch: ScenarioSchedule) -> User | None:
    if sch.created_by:
        u = db.query(User).filter(User.id == sch.created_by).first()
        if u:
            return u
    return db.query(User).filter(User.role == "admin").order_by(User.id).first()


def _advance_next_run(
    db: Session,
    sch: ScenarioSchedule,
    *,
    after_fire_utc: datetime,
) -> datetime | None:
    """Возвращает новое next_run_at (UTC) или None если расписание исчерпано (one-time)."""
    st = (sch.schedule_type or "").strip().lower()
    if st == "once":
        return None
    if st == "interval":
        if not sch.interval_seconds or sch.interval_seconds < 60:
            raise ValueError("interval_seconds должен быть >= 60")
        return compute_next_interval(
            sch.interval_seconds,
            last_run_at=after_fire_utc,
            anchor_utc=None,
        )
    if st == "cron":
        if not (sch.cron_expr or "").strip():
            raise ValueError("Для cron нужно cron_expr")
        return compute_next_cron(
            sch.cron_expr or "",
            tz_name=sch.timezone or "UTC",
            after_utc=after_fire_utc,
        )
    raise ValueError(f"Неизвестный schedule_type: {sch.schedule_type}")


@celery_app.task(name="app.tasks.scenario_scheduler.poll_due_schedules")
def poll_due_schedules() -> dict[str, Any]:
    """Периодически вызывается Beat: обрабатывает due-записи scenario_schedules."""
    now = datetime.now(UTC)
    processed = 0
    errors = 0
    skipped_parallel = 0
    db = SessionLocal()
    try:
        due_q = db.query(ScenarioSchedule).filter(
            ScenarioSchedule.enabled.is_(True),
            ScenarioSchedule.next_run_at.isnot(None),
            ScenarioSchedule.next_run_at <= now,
        )
        due_n = due_q.count()
        if _METRICS:
            due_schedules_queue_depth.set(float(due_n))
            oldest = (
                db.query(ScenarioSchedule)
                .filter(
                    ScenarioSchedule.enabled.is_(True),
                    ScenarioSchedule.next_run_at.isnot(None),
                    ScenarioSchedule.next_run_at <= now,
                )
                .order_by(ScenarioSchedule.next_run_at.asc())
                .first()
            )
            if oldest and oldest.next_run_at:
                nr = oldest.next_run_at
                if nr.tzinfo is None:
                    nr = nr.replace(tzinfo=UTC)
                lag = max(0.0, (now - nr).total_seconds())
                schedule_lag_seconds.set(lag)

        q = (
            db.query(ScenarioSchedule)
            .filter(
                ScenarioSchedule.enabled.is_(True),
                ScenarioSchedule.next_run_at.isnot(None),
                ScenarioSchedule.next_run_at <= now,
            )
            .order_by(ScenarioSchedule.next_run_at.asc())
            .limit(50)
        )
        rows = q.all()
        for sch in rows:
            try:
                user = _user_for_schedule(db, sch)
                if not user:
                    sch.last_error = "Нет пользователя для запуска (создатель удалён, нет admin)"
                    sch.updated_at = now
                    db.commit()
                    errors += 1
                    continue

                ok, err = try_enqueue_schedule(
                    db,
                    user=user,
                    scenario_slug=sch.scenario_slug,
                    payload_template=dict(sch.payload_template or {}),
                    schedule_id=sch.id,
                    max_parallel_runs=max(1, sch.max_parallel_runs or 1),
                )
                if not ok and err is None:
                    skipped_parallel += 1
                    # не двигаем next_run_at — попробуем в следующем тике
                    continue
                if not ok and err:
                    sch.last_error = err[:4000]
                    sch.updated_at = now
                    db.commit()
                    errors += 1
                    if _METRICS:
                        scheduled_jobs_failed.inc()
                    continue

                fire_time = now
                sch.last_run_at = fire_time
                sch.last_error = None
                st = (sch.schedule_type or "").strip().lower()
                if st == "once":
                    sch.enabled = False
                    sch.next_run_at = None
                else:
                    sch.next_run_at = _advance_next_run(db, sch, after_fire_utc=fire_time)
                sch.updated_at = datetime.now(UTC)
                db.commit()
                processed += 1
                if _METRICS:
                    scheduled_jobs_total.labels(status="enqueued").inc()
            except Exception as e:
                logger.exception("poll schedule %s", sch.id)
                try:
                    sch.last_error = str(e)[:4000]
                    sch.updated_at = datetime.now(UTC)
                    db.commit()
                except Exception:
                    db.rollback()
                errors += 1
                if _METRICS:
                    scheduled_jobs_failed.inc()
        return {
            "ok": True,
            "processed": processed,
            "errors": errors,
            "skipped_parallel": skipped_parallel,
            "checked": len(rows),
        }
    finally:
        db.close()


def initial_next_run_at(sch: ScenarioSchedule, *, anchor_utc: datetime | None = None) -> datetime | None:
    """Вычисляет первый next_run_at при создании/включении расписания."""
    st = (sch.schedule_type or "").strip().lower()
    now = anchor_utc or datetime.now(UTC)
    if st == "once":
        if sch.run_at is None:
            return None
        ra = sch.run_at
        if ra.tzinfo is None:
            tz = resolve_tz(sch.timezone or "UTC")
            ra = ra.replace(tzinfo=tz)
        return ra.astimezone(UTC)
    if st == "interval":
        if not sch.interval_seconds or sch.interval_seconds < 60:
            raise ValueError("interval_seconds должен быть >= 60")
        return compute_next_interval(sch.interval_seconds, last_run_at=None, anchor_utc=now)
    if st == "cron":
        return compute_next_cron(
            sch.cron_expr or "",
            tz_name=sch.timezone or "UTC",
            after_utc=now,
        )
    raise ValueError(f"Неизвестный schedule_type: {sch.schedule_type}")
