"""
@file: quality_sync_service.py
@description: Оркестрация синхронизации отчётов качества из ЕСПП
@dependencies: quality_report_downloader, quality_csv_parser, importer, database
@created: 2025-03-17
"""

import json
import logging
from datetime import date, datetime, timedelta
from pathlib import Path

from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.sco.models import ScoQualityExtended, ScoQualityKpi, ScoSyncJob, ScoWeekPeriod
from app.sco.services.db_repository import ensure_week_period
from app.sco.services.importer import import_quality_extended_from_data, import_quality_from_data
from app.sco.services.quality_csv_parser import (
    parse_dynamics_csv,
    parse_rg_dashboard_csv,
    parse_timeliness_csv,
)
from app.sco.services.quality_report_downloader import QualityReportDownloader
from app.sco.utils.date_utils import week_monday

logger = logging.getLogger(__name__)


def _parse_date(s: str | None) -> date | None:
    if not s or not str(s).strip():
        return None
    s = str(s).strip()[:10]
    for fmt in ("%Y-%m-%d", "%d.%m.%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def _weeks_in_range(start: date, end: date) -> list[date]:
    """Список понедельников недель в диапазоне [start, end]."""
    weeks = []
    current = week_monday(start)
    end_monday = week_monday(end)
    while current <= end_monday:
        weeks.append(current)
        current += timedelta(days=7)
    return weeks


def _update_quality_job(job_id: int, **kwargs) -> None:
    if "updated_at" not in kwargs:
        kwargs["updated_at"] = datetime.utcnow().isoformat() + "Z"
    with SessionLocal() as session:
        job = session.get(ScoSyncJob, job_id)
        if job:
            for k, v in kwargs.items():
                if hasattr(job, k):
                    setattr(job, k, v)
            session.commit()


def run_quality_sync(
    start_date_str: str | None = None,
    end_date_str: str | None = None,
) -> dict:
    """
    Синхронизация отчётов качества: выгрузка CSV за каждую неделю, парсинг, импорт в БД.
    """
    started_at = datetime.utcnow().isoformat() + "Z"
    job_id: int | None = None
    logger.info(
        "=== СИНХРОНИЗАЦИЯ КАЧЕСТВА: старт (start=%s, end=%s) ===",
        start_date_str or "auto", end_date_str or "auto",
    )

    try:
        if start_date_str and end_date_str:
            start_date = _parse_date(start_date_str)
            end_date = _parse_date(end_date_str)
            if not start_date or not end_date:
                return _finish_quality_empty(started_at, "Неверный формат дат (ожидается YYYY-MM-DD)")
        else:
            with SessionLocal() as session:
                last_week = _get_last_quality_week(session)
                if last_week:
                    start_date = last_week + timedelta(days=7)
                else:
                    from app.sco.services.settings_loader import get_sync_reference_start
                    start_date = week_monday(get_sync_reference_start())
                end_date = date.today()

        if start_date > end_date:
            return _finish_quality_empty(started_at, None, success=True)

        weeks = _weeks_in_range(start_date, end_date)
        total_weeks = len(weeks)
        if total_weeks == 0:
            return _finish_quality_empty(started_at, None, success=True)

        job_id = _create_quality_job(started_at, total_weeks, start_date, end_date)
        _update_quality_job(job_id, progress_pct=1.0, phase="download")

        with SessionLocal() as _qdb:
            downloader = QualityReportDownloader(db=_qdb)
            weeks_loaded = 0
            errors: list[str] = []

            for idx, week_start in enumerate(weeks):
                week_label = f"W{week_start.isocalendar()[1]:02d} {week_start.year}"
                try:
                    quality_path, quality_err = downloader.download_quality_week(
                        week_start, sync_start=start_date, sync_end=end_date
                    )
                    timeliness_path, timeliness_err = downloader.download_timeliness_week(
                        week_start, sync_start=start_date, sync_end=end_date
                    )
                    dynamics_path, dynamics_err = downloader.download_dynamics_week(
                        week_start, sync_start=start_date, sync_end=end_date
                    )

                    kpi_path = quality_path if quality_path else timeliness_path
                    kpi_err = quality_err if not quality_path else None
                    if quality_err and "500" in str(quality_err):
                        logger.info("%s: Quality 500, fallback на Timeliness", week_label)

                    if not kpi_path and not dynamics_path:
                        parts = [f"{week_label}: не удалось загрузить отчёты"]
                        if kpi_err or dynamics_err:
                            if kpi_err:
                                parts.append(f"Quality/Timeliness: {kpi_err}")
                            if dynamics_err:
                                parts.append(f"Динамика: {dynamics_err}")
                        errors.append(". ".join(parts))
                        logger.info("%s: KPI и Dynamics не загружены (quality=%s, timeliness=%s, dynamics=%s)", week_label, quality_path, timeliness_path, dynamics_path)
                        _update_quality_job(
                            job_id,
                            processed_days=idx + 1,
                            days_loaded=weeks_loaded,
                            days_skipped=len(errors),
                            progress_pct=min(95.0, 10 + (idx + 1) / total_weeks * 80),
                            phase="download",
                        )
                        continue

                    with SessionLocal() as session:
                        week = ensure_week_period(session, week_start)
                        has_kpi = session.query(ScoQualityKpi).filter_by(week_id=week.id).first() is not None
                        has_ext = session.query(ScoQualityExtended).filter_by(week_id=week.id).first() is not None

                        imported = 0
                        ext_from_quality = False
                        if kpi_path and not has_kpi:
                            data = (
                                parse_rg_dashboard_csv(kpi_path)
                                if quality_path
                                else parse_timeliness_csv(kpi_path)
                            )
                            n_q = len(data.get("groups") or [])
                            if n_q:
                                imported += import_quality_from_data(session, data, week)
                                if quality_path and not has_ext:
                                    has_extended = any(
                                        g.get("returned") is not None or g.get("complaint") is not None
                                        or g.get("thanks") is not None or g.get("excellent") is not None
                                        or g.get("good") is not None or g.get("bad") is not None
                                        for g in (data.get("groups") or [])
                                    )
                                    if has_extended:
                                        imported += import_quality_extended_from_data(session, data, week)
                                        ext_from_quality = True
                            else:
                                msg = f"{week_label}: {'Quality' if quality_path else 'Timeliness'} CSV пуст (0 групп)"
                                errors.append(msg)
                                logger.warning("%s, путь: %s", msg, kpi_path)
                        if dynamics_path and not has_ext and not ext_from_quality:
                            data = parse_dynamics_csv(dynamics_path)
                            n_d = len(data.get("groups") or [])
                            if n_d:
                                imported += import_quality_extended_from_data(session, data, week)
                            else:
                                msg = f"{week_label}: Dynamics CSV пуст (0 групп)"
                                errors.append(msg)
                                logger.warning("%s, путь: %s", msg, dynamics_path)

                        if (kpi_path or dynamics_path) and imported == 0:
                            if has_kpi and has_ext:
                                msg = f"{week_label}: пропуск (данные уже в БД)"
                                errors.append(msg)
                            logger.info(
                                "%s: пропуск (has_kpi=%s, has_ext=%s) или парсер вернул 0 групп",
                                week_label, has_kpi, has_ext,
                            )

                        if imported > 0:
                            session.commit()
                            weeks_loaded += 1
                            logger.info("Импорт %s: %d записей", week_label, imported)

                    _update_quality_job(
                        job_id,
                        processed_days=idx + 1,
                        days_loaded=weeks_loaded,
                        days_skipped=len(errors),
                        progress_pct=min(95.0, 10 + (idx + 1) / total_weeks * 80),
                        phase="import",
                    )

                except Exception as e:
                    errors.append(f"{week_label}: {e}")
                    logger.exception("Ошибка при обработке %s", week_label)

        _update_quality_job(
            job_id,
            finished_at=datetime.utcnow().isoformat() + "Z",
            updated_at=datetime.utcnow().isoformat() + "Z",
            days_loaded=weeks_loaded,
            days_skipped=len(errors),
            progress_pct=100.0,
            success=1 if weeks_loaded > 0 else 0,
            errors_json=json.dumps(errors, ensure_ascii=False),
            failed_dates_json=json.dumps([], ensure_ascii=False),
            phase="done",
        )

        logger.info(
            "=== СИНХРОНИЗАЦИЯ КАЧЕСТВА ЗАВЕРШЕНА: загружено %d нед., ошибок %d ===",
            weeks_loaded, len(errors),
        )

    except Exception as e:
        logger.exception("=== СИНХРОНИЗАЦИЯ КАЧЕСТВА: необработанная ошибка — %s ===", e)
        if job_id is not None:
            try:
                _update_quality_job(
                    job_id,
                    finished_at=datetime.utcnow().isoformat() + "Z",
                    success=0,
                    errors_json=json.dumps([str(e)], ensure_ascii=False),
                    phase="error",
                )
            except Exception:
                pass

    return get_quality_sync_status()


def _create_quality_job(
    started_at: str,
    total_weeks: int,
    start_date: date,
    end_date: date,
) -> int:
    now_iso = datetime.utcnow().isoformat() + "Z"
    with SessionLocal() as session:
        job = ScoSyncJob(
            started_at=started_at,
            finished_at=None,
            updated_at=now_iso,
            total_days=total_weeks,
            processed_days=0,
            days_loaded=0,
            days_skipped=0,
            progress_pct=0.0,
            success=0,
            errors_json="[]",
            failed_dates_json="[]",
            phase="download",
            start_date=start_date.isoformat(),
            end_date=end_date.isoformat(),
            job_type="quality",
        )
        session.add(job)
        session.flush()
        job_id = job.id
        session.commit()
    logger.info("QualityScoSyncJob #%s создан: %d недель, %s — %s", job_id, total_weeks, start_date, end_date)
    return job_id


def _finish_quality_empty(started_at: str, error: str | None, success: bool = False) -> dict:
    errors = [error] if error else []
    now_iso = datetime.utcnow().isoformat() + "Z"
    with SessionLocal() as session:
        job = ScoSyncJob(
            started_at=started_at,
            finished_at=now_iso,
            updated_at=now_iso,
            total_days=0,
            processed_days=0,
            days_loaded=0,
            days_skipped=0,
            progress_pct=100.0 if success else 0.0,
            success=1 if success else 0,
            errors_json=json.dumps(errors, ensure_ascii=False),
            failed_dates_json="[]",
            phase="done",
            job_type="quality",
        )
        session.add(job)
        session.commit()
        return _job_to_status(job)


def _get_last_quality_week(session: Session) -> date | None:
    row = (
        session.query(ScoWeekPeriod.start_date)
        .join(ScoQualityKpi, ScoQualityKpi.week_id == ScoWeekPeriod.id)
        .order_by(ScoWeekPeriod.start_date.desc())
        .first()
    )
    return row[0] if row else None


def get_last_quality_week() -> date | None:
    """Последняя неделя с данными ScoQualityKpi в БД."""
    with SessionLocal() as session:
        return _get_last_quality_week(session)


def _job_to_status(job: ScoSyncJob | None) -> dict:
    if job is None:
        return {
            "job_id": None,
            "started_at": None,
            "finished_at": None,
            "updated_at": None,
            "total_weeks": 0,
            "processed_weeks": 0,
            "weeks_loaded": 0,
            "weeks_skipped": 0,
            "progress_pct": 0.0,
            "errors": [],
            "success": False,
            "status": "idle",
            "phase": "idle",
            "job_type": "quality",
        }
    try:
        err_list = json.loads(job.errors_json or "[]")
    except Exception:
        err_list = []
    weeks_loaded = job.days_loaded or 0
    is_success = bool(job.success)
    all_skip_only = err_list and all("пропуск (данные уже в БД)" in e for e in err_list)
    if is_success and weeks_loaded > 0:
        status = "ok"
    elif is_success and weeks_loaded == 0 and (not err_list or all_skip_only):
        status = "skipped"
    else:
        status = "error"
    return {
        "job_id": job.id,
        "started_at": job.started_at,
        "finished_at": job.finished_at,
        "updated_at": getattr(job, "updated_at", None),
        "total_weeks": job.total_days or 0,
        "processed_weeks": job.processed_days or 0,
        "weeks_loaded": weeks_loaded,
        "weeks_skipped": job.days_skipped or 0,
        "progress_pct": job.progress_pct or 0.0,
        "errors": err_list,
        "success": is_success,
        "status": status,
        "phase": getattr(job, "phase", None) or "unknown",
        "job_type": getattr(job, "job_type", None) or "quality",
    }


def get_quality_sync_status() -> dict:
    """Статус последней синхронизации качества."""
    with SessionLocal() as session:
        job = (
            session.query(ScoSyncJob)
            .filter(ScoSyncJob.job_type == "quality")
            .order_by(ScoSyncJob.id.desc())
            .first()
        )
        return _job_to_status(job)
