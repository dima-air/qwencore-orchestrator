"""
@file: sync_router.py
@description: Эндпоинты синхронизации данных из ЕСПП
@dependencies: FastAPI, sync_service
@created: 2025-03-17
"""

import logging

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.sco.services.quality_report_downloader import QualityReportDownloader, clear_quality_cache
from app.sco.services.quality_sync_service import get_quality_sync_status, run_quality_sync
from app.sco.services.report_downloader import ReportDownloader
from app.sco.services.settings_loader import get_dynamics_report_path, get_timeliness_report_path
from app.sco.services.sync_service import (
    find_missing_days,
    get_sync_status,
    interrupt_sync_job,
    retry_failed,
    run_sync,
    run_sync_auto_24h,
    run_sync_overnight,
)

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/sync/auto-24h")
async def post_sync_auto_24h(
    background_tasks: BackgroundTasks,
    start_date: str | None = Query(None, description="Дата начала (YYYY-MM-DD)"),
    end_date: str | None = Query(None, description="Дата окончания (YYYY-MM-DD)"),
    duration_hours: float = Query(24.0, ge=0.5, le=168, description="Длительность в часах (0.5–168)"),
    interval_minutes: int = Query(30, ge=5, le=1440, description="Интервал между попытками в минутах"),
):
    """Запускает авто-выгрузку на указанную длительность (по умолчанию 24 ч) с повторными попытками при сбоях ЕСПП."""
    logger.info("POST /sync/auto-24h: duration=%.1fh, interval=%d min", duration_hours, interval_minutes)
    background_tasks.add_task(run_sync_auto_24h, start_date, end_date, duration_hours, interval_minutes)
    return {
        "message": "Авто-выгрузка запущена",
        "status": "started",
        "duration_hours": duration_hours,
        "interval_minutes": interval_minutes,
    }


@router.post("/sync/overnight")
async def post_sync_overnight(
    background_tasks: BackgroundTasks,
    duration_hours: float = Query(24.0, ge=0.5, le=168, description="Длительность в часах (0.5–168)"),
    interval_minutes: int = Query(30, ge=5, le=1440, description="Интервал между попытками в минутах"),
):
    """Ночная выгрузка: 2026 затем 2025, с авто-retry при ошибках ЕСПП."""
    logger.info("POST /sync/overnight: duration=%.1fh, interval=%d min", duration_hours, interval_minutes)
    background_tasks.add_task(run_sync_overnight, duration_hours, interval_minutes)
    return {
        "message": "Ночная выгрузка запущена (2026 → 2025)",
        "status": "started",
        "duration_hours": duration_hours,
        "interval_minutes": interval_minutes,
    }


@router.post("/sync")
async def post_sync(
    background_tasks: BackgroundTasks,
    start_date: str | None = Query(None, description="Дата начала (YYYY-MM-DD)"),
    end_date: str | None = Query(None, description="Дата окончания (YYYY-MM-DD)"),
):
    """Запускает синхронизацию данных из ЕСПП (выгрузка CSV, агрегация, импорт в БД)."""
    logger.info("POST /sync: start_date=%s, end_date=%s", start_date, end_date)
    background_tasks.add_task(run_sync, start_date, end_date)
    return {"message": "Синхронизация запущена", "status": "started"}


@router.post("/sync/retry")
async def post_sync_retry(
    background_tasks: BackgroundTasks,
    job_id: int | None = Query(None, description="ID исходной задачи (необязательно)"),
):
    """Дозагрузка проваленных дней из последней (или указанной) синхронизации."""
    logger.info("POST /sync/retry: job_id=%s", job_id)
    background_tasks.add_task(retry_failed, job_id)
    return {"message": "Дозагрузка запущена", "status": "started"}


@router.post("/sync/interrupt")
async def post_sync_interrupt(job_id: int = Query(..., description="ID задачи для прерывания")):
    """Помечает задачу как прерванную (разблокирует кнопки, если процесс завис)."""
    ok = interrupt_sync_job(job_id)
    return {"ok": ok, "message": "Задача помечена как прерванная" if ok else "Задача уже завершена или не найдена"}


@router.get("/sync/status")
async def get_sync_status_endpoint():
    """Возвращает статус последней синхронизации."""
    return get_sync_status()


@router.get("/sync/gaps")
async def get_sync_gaps():
    """Возвращает календарные дни без данных от точки отсчёта синхронизации до вчера (включая выходные, 7×24)."""
    return find_missing_days()


@router.post("/sync/quality")
async def post_sync_quality(
    background_tasks: BackgroundTasks,
    start_date: str | None = Query(None, description="Дата начала (YYYY-MM-DD)"),
    end_date: str | None = Query(None, description="Дата окончания (YYYY-MM-DD)"),
):
    """Запускает синхронизацию отчётов качества (Уровень качества + Динамика обращений)."""
    logger.info("POST /sync/quality: start_date=%s, end_date=%s", start_date, end_date)
    background_tasks.add_task(run_quality_sync, start_date, end_date)
    return {"message": "Синхронизация качества запущена", "status": "started"}


@router.get("/sync/quality/status")
async def get_sync_quality_status():
    """Возвращает статус последней синхронизации отчётов качества."""
    return get_quality_sync_status()


@router.delete("/sync/quality/cache")
async def delete_sync_quality_cache(
    year: int | None = Query(None, description="Год (например 2026). Если не указан — удаляются все файлы"),
):
    """Удаляет кэшированные CSV отчётов качества. При смене параметров (ЦТС, полигон) нужно сбросить кэш."""
    deleted = clear_quality_cache(year)
    return {"ok": True, "deleted": deleted, "message": f"Удалено {deleted} файлов"}


@router.get("/sync/quality/test-connection")
async def get_sync_quality_test_connection(db: Session = Depends(get_db)):
    """
    Проверка доступности отчётов качества на сервере АИХ ИТ.
    Возвращает статус GET для отчётов (Своевременность, Динамика обращений).
    """
    downloader = QualityReportDownloader(db=db)
    if not downloader.user or not downloader.password:
        return {
            "ok": False,
            "error": "REPORT_USER/REPORT_PASSWORD не заданы",
            "timeliness": None,
            "dynamics": None,
        }
    result = {"ok": True, "timeliness": None, "dynamics": None}
    for name, path_getter in [("timeliness", get_timeliness_report_path), ("dynamics", get_dynamics_report_path)]:
        path = path_getter()
        if not path:
            result[name] = {"ok": False, "error": f"{name}_report_path не задан"}
            continue
        try:
            with downloader._session() as session:
                resp = session.get(downloader.url, params={"ItemPath": path}, timeout=30)
                result[name] = {
                    "ok": resp.status_code == 200,
                    "status_code": resp.status_code,
                    "error": None if resp.ok else f"HTTP {resp.status_code}",
                }
        except Exception as e:
            result[name] = {"ok": False, "error": str(e), "status_code": None}
            result["ok"] = False
    return result


@router.get("/sync/test-connection")
async def get_sync_test_connection(db: Session = Depends(get_db)):
    """
    Проверка доступности сервера отчётов АИХ ИТ: GET к странице отчёта.
    """
    downloader = ReportDownloader(db=db)
    if not downloader.user or not downloader.password:
        return {
            "ok": False,
            "error": "REPORT_USER/REPORT_PASSWORD не заданы",
            "status_code": None,
            "body_preview": "",
        }
    try:
        with downloader._session() as session:
            resp = session.get(downloader.url, params=downloader.params, timeout=30)
            body_preview = resp.text[:500] if resp.text else ""
            return {
                "ok": resp.status_code == 200,
                "error": None if resp.ok else f"HTTP {resp.status_code}",
                "status_code": resp.status_code,
                "body_preview": body_preview,
            }
    except Exception as e:
        logger.exception("test-connection: %s", e)
        return {
            "ok": False,
            "error": str(e),
            "status_code": None,
            "body_preview": "",
        }
