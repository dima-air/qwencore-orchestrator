"""
@file: sco_sync.py
@description: Фоновые задачи Celery для модуля СЦО (выгрузка отчётов АИХ ИТ).
@dependencies: celery, app.sco.services.sync_service
@created: 2026-03-30
"""

from __future__ import annotations

import logging

from app.celery_app import celery_app
from app.sco.services.sync_service import run_sync, run_sync_overnight

logger = logging.getLogger(__name__)


@celery_app.task(name="app.tasks.sco_sync.sco_incremental_sync")
def sco_incremental_sync() -> dict:
    """
    Догрузка дневных CSV до «вчера» с учётом sco_sync_delay_days.
    Расписание: Celery Beat, час UTC = sco_sync_schedule_hour (если включён sco_celery_beat_enabled).
    """
    logger.info("Celery: sco_incremental_sync старт")
    try:
        result = run_sync()
        logger.info(
            "Celery: sco_incremental_sync завершено success=%s days_loaded=%s",
            result.get("success"),
            result.get("days_loaded"),
        )
        return result
    except Exception:
        logger.exception("Celery: sco_incremental_sync ошибка")
        raise


@celery_app.task(name="app.tasks.sco_sync.sco_overnight_sync")
def sco_overnight_sync() -> None:
    """
    Ночной режим: фазы CSV по годам + качество (долгая задача).
    Включается в Beat только при sco_celery_beat_enabled и sco_sync_overnight_enabled.
    """
    logger.info("Celery: sco_overnight_sync старт")
    try:
        run_sync_overnight()
        logger.info("Celery: sco_overnight_sync завершено")
    except Exception:
        logger.exception("Celery: sco_overnight_sync ошибка")
        raise
