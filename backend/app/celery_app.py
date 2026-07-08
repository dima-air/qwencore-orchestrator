"""
@file: celery_app.py
@description: Celery-приложение и расписание Beat (проверка СДО).
@dependencies: celery
@created: 2026-03-24
"""

from celery import Celery
from celery.schedules import crontab

from app.core.config import get_settings
from app.services.app_settings_service import read_celery_schedule_overrides


def create_celery() -> Celery:
    settings = get_settings()
    beat_interval_min, beat_enabled, task_ttl = read_celery_schedule_overrides()
    # Eager: без Redis — иначе delay() всё равно трогает result backend (redis).
    if settings.celery_task_always_eager:
        broker_url = "memory://"
        result_backend = "cache+memory://"
    else:
        broker_url = settings.celery_broker_url
        result_backend = settings.celery_result_backend
    app = Celery(
        "smartlms",
        broker=broker_url,
        backend=result_backend,
        include=[
            "app.tasks.sdo_health",
            "app.tasks.demo_progress",
            "app.tasks.scenario_upload_courses_browser",
            "app.tasks.scenario_dispatcher",
            "app.tasks.orchestrator_chord",
            "app.tasks.scenario_scheduler",
            "app.tasks.cleanup",
            "app.tasks.labor_batch",
            "app.tasks.sco_sync",
        ],
    )
    # Очередь default — docker-compose worker (-Q default,celery). Наряды ЕСПП — httpx, без Playwright.
    # Playwright-сценарии: browser_headless / browser_headed (worker-browser, Dockerfile.playwright).
    app.conf.update(
        task_default_queue="default",
        task_serializer="json",
        accept_content=["json"],
        result_serializer="json",
        timezone="UTC",
        enable_utc=True,
        task_track_started=True,
        result_extended=True,
        # Лимит времени задач: по умолчанию 15 дней (ответ заказчика в qa.md)
        task_time_limit=task_ttl,
        task_soft_time_limit=max(60, task_ttl - 60),
    )
    if settings.celery_task_always_eager:
        app.conf.update(
            task_always_eager=True,
            task_eager_propagates=True,
        )
    elif settings.celery_redis_priority_queue and broker_url.startswith("redis://"):
        bt = dict(app.conf.broker_transport_options or {})
        bt.setdefault("queue_order_strategy", "priority")
        bt.setdefault("priority_steps", list(range(10)))
        app.conf.broker_transport_options = bt
    if beat_enabled:
        beat_schedule: dict = {
            "sdo-health-all": {
                "task": "app.tasks.sdo_health.check_all_sdo_connections",
                "schedule": crontab(minute=f"*/{beat_interval_min}"),
            },
            # Авто-очистка старых записей журнала и загрузок — ежедневно в 02:00 UTC
            "cleanup-old-records": {
                "task": "app.tasks.cleanup.cleanup_old_records",
                "schedule": crontab(hour=2, minute=0),
            },
            # Плановые запуски сценариев (scenario_schedules.next_run_at)
            "scenario-scheduler-poll": {
                "task": "app.tasks.scenario_scheduler.poll_due_schedules",
                "schedule": crontab(minute="*"),
            },
        }
        if settings.sco_celery_beat_enabled:
            h = max(0, min(23, settings.sco_sync_schedule_hour))
            beat_schedule["sco-sync-incremental"] = {
                "task": "app.tasks.sco_sync.sco_incremental_sync",
                "schedule": crontab(hour=h, minute=0),
            }
            if settings.sco_sync_overnight_enabled:
                oh = max(0, min(23, settings.sco_celery_overnight_hour_utc))
                beat_schedule["sco-sync-overnight"] = {
                    "task": "app.tasks.sco_sync.sco_overnight_sync",
                    "schedule": crontab(hour=oh, minute=15),
                }
        app.conf.beat_schedule = beat_schedule
    return app


celery_app = create_celery()
