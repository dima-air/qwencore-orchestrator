"""
@file: cleanup.py
@description: Celery Beat-задача авто-очистки scenario_runs и stored_files.
  Параметры: SCENARIO_RUNS_RETENTION_DAYS, SCENARIO_RUNS_MAX_RECORDS,
             STORED_FILES_RETENTION_DAYS (из config.py / .env).
@created: 2026-03-23
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.celery_app import celery_app
from app.core.config import Settings, get_settings
from app.db.session import SessionLocal
from app.models.scenario_run import ScenarioRun
from app.models.stored_file import StoredFile

logger = logging.getLogger(__name__)

_BATCH_STORED = 500


def _delete_old_scenario_runs(db: Session, settings: Settings) -> dict[str, int]:
    deleted_age = 0
    deleted_cap = 0

    if settings.scenario_runs_retention_days > 0:
        cutoff = datetime.now(UTC) - timedelta(days=settings.scenario_runs_retention_days)
        res = db.execute(delete(ScenarioRun).where(ScenarioRun.created_at < cutoff))
        deleted_age = int(res.rowcount or 0)
        db.commit()

    if settings.scenario_runs_max_records > 0:
        total = db.scalar(select(func.count()).select_from(ScenarioRun)) or 0
        excess = int(total) - settings.scenario_runs_max_records
        if excess > 0:
            oldest_ids = db.scalars(
                select(ScenarioRun.id).order_by(ScenarioRun.created_at.asc()).limit(excess)
            ).all()
            if oldest_ids:
                res2 = db.execute(delete(ScenarioRun).where(ScenarioRun.id.in_(oldest_ids)))
                deleted_cap = int(res2.rowcount or 0)
            db.commit()

    return {"deleted_by_age": deleted_age, "deleted_by_cap": deleted_cap}


def _delete_old_stored_files(db: Session, settings: Settings) -> dict[str, int]:
    if settings.stored_files_retention_days <= 0:
        return {"deleted_files": 0, "missing_on_disk": 0}

    cutoff = datetime.now(UTC) - timedelta(days=settings.stored_files_retention_days)
    upload_root = Path(settings.upload_dir)
    deleted = 0
    missing = 0

    while True:
        rows = db.scalars(
            select(StoredFile).where(StoredFile.created_at < cutoff).limit(_BATCH_STORED)
        ).all()
        if not rows:
            break
        for row in rows:
            try:
                file_path = upload_root / row.storage_relpath
                if file_path.exists():
                    file_path.unlink()
                else:
                    missing += 1
                db.delete(row)
                deleted += 1
            except OSError as exc:
                logger.warning("cleanup: не удалось удалить файл %s: %s", row.storage_relpath, exc)
        db.commit()

    return {"deleted_files": deleted, "missing_on_disk": missing}


@celery_app.task(name="app.tasks.cleanup.cleanup_old_records")
def cleanup_old_records() -> dict[str, object]:
    """Удалить старые scenario_runs и stored_files согласно настройкам retention."""
    settings = get_settings()
    db = SessionLocal()
    try:
        runs_result = _delete_old_scenario_runs(db, settings)
        files_result = _delete_old_stored_files(db, settings)
        result: dict[str, object] = {
            "scenario_runs": runs_result,
            "stored_files": files_result,
        }
        logger.info("cleanup: %s", result)
        return result
    finally:
        db.close()
