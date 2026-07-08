"""
@file: sync_service.py
@description: Оркестрация синхронизации: выгрузка CSV с ЕСПП, агрегация, импорт в БД
@dependencies: report_downloader, csv_aggregator, database
@created: 2025-03-17
"""

import json
import logging
import time
from datetime import date, datetime, timedelta
from pathlib import Path

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.sco.models import ScoDailyMetric, ScoSyncJob, ScoWeekPeriod, ScoWeeklySummary
from app.sco.services.csv_aggregator import aggregate_csv
from app.sco.services.db_repository import ensure_week_period
from app.sco.services.quality_sync_service import run_quality_sync
from app.sco.services.report_downloader import CONSECUTIVE_FAIL_PAUSE, ReportDownloader
from app.sco.services.settings_loader import get_sync_reference_start
from app.sco.utils.debug_log import dbg
from app.sco.utils.numeric import safe_float


def _dbg(msg: str, data: dict | None = None, hypothesis: str = "") -> None:
    dbg(msg, data, hypothesis, location="sync_service.py")

logger = logging.getLogger(__name__)


def _parse_date_str(s: str) -> date | None:
    if not s or not str(s).strip():
        return None
    s = str(s).strip()
    for fmt in ("%d.%m.%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s[:10], fmt).date()
        except ValueError:
            continue
    return None


def _get_last_date_in_db(session: Session) -> date | None:
    rows = session.query(ScoDailyMetric.date_str).all()
    dates = [_parse_date_str(r[0]) for r in rows if r[0]]
    valid = [d for d in dates if d is not None]
    return max(valid) if valid else None


def _parse_yyyy_mm_dd(s: str | None) -> date | None:
    if not s or not str(s).strip():
        return None
    try:
        return datetime.strptime(str(s).strip()[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _count_days(start: date, end: date) -> int:
    """Количество дней в диапазоне (включая выходные)."""
    return max(0, (end - start).days + 1)


def _update_sync_job(job_id: int, **kwargs) -> None:
    """Обновляет ScoSyncJob в отдельной сессии — прогресс виден другим запросам сразу."""
    if "updated_at" not in kwargs:
        kwargs["updated_at"] = datetime.utcnow().isoformat() + "Z"
    with SessionLocal() as session:
        job = session.get(ScoSyncJob, job_id)
        if job:
            for k, v in kwargs.items():
                if hasattr(job, k):
                    setattr(job, k, v)
            session.commit()
            if "progress_pct" in kwargs:
                logger.info(
                    "ScoSyncJob #%s: phase=%s progress=%.1f%% (processed=%s/%s loaded=%s failed=%s)",
                    job_id,
                    kwargs.get("phase", "?"),
                    kwargs.get("progress_pct", 0),
                    kwargs.get("processed_days", "?"),
                    kwargs.get("total_days", "?"),
                    kwargs.get("days_loaded", "?"),
                    kwargs.get("days_skipped", "?"),
                )


def _create_sync_job(
    started_at: str,
    total_days: int,
    start_date: date,
    end_date: date,
    retry_of: int | None = None,
    start_date_str: str | None = None,
    end_date_str: str | None = None,
) -> int:
    """Создаёт ScoSyncJob и возвращает его id."""
    sd = start_date_str or start_date.isoformat()
    ed = end_date_str or end_date.isoformat()
    now_iso = datetime.utcnow().isoformat() + "Z"
    with SessionLocal() as session:
        job = ScoSyncJob(
            started_at=started_at,
            finished_at=None,
            updated_at=now_iso,
            total_days=total_days,
            processed_days=0,
            days_loaded=0,
            days_skipped=0,
            progress_pct=0.0,
            success=0,
            errors_json="[]",
            failed_dates_json="[]",
            retry_of_job_id=retry_of,
            phase="download",
            start_date=sd,
            end_date=ed,
        )
        session.add(job)
        session.flush()
        job_id = job.id
        session.commit()
    logger.info("ScoSyncJob #%s создан: total_days=%s, диапазон %s — %s, retry_of=%s", job_id, total_days, start_date, end_date, retry_of)
    _dbg("sync_job_created", {"job_id": job_id, "total_days": total_days, "start": str(start_date), "end": str(end_date)}, "H1")
    return job_id


def run_sync(
    start_date_str: str | None = None,
    end_date_str: str | None = None,
    retry_dates: list[str] | None = None,
    retry_of_job_id: int | None = None,
    retry_indefinitely: bool = False,
) -> dict:
    """
    Синхронизация: день за днём выгружает CSV, агрегирует, импортирует.
    Прогресс обновляется после каждого дня.
    """
    started_at = datetime.utcnow().isoformat() + "Z"
    job_id: int | None = None
    logger.info("=== СИНХРОНИЗАЦИЯ: старт (start=%s, end=%s, retry_dates=%s) ===",
                start_date_str or "auto", end_date_str or "auto",
                len(retry_dates) if retry_dates else 0)
    _dbg("run_sync_start", {"start": start_date_str, "end": end_date_str, "retry_count": len(retry_dates) if retry_dates else 0}, "H1")

    try:
        if retry_dates:
            dates_to_sync = sorted([_parse_yyyy_mm_dd(d) for d in retry_dates if _parse_yyyy_mm_dd(d)])
            if not dates_to_sync:
                return _finish_empty_job(started_at, "Нет валидных дат для дозагрузки")
            start_date = dates_to_sync[0]
            end_date = dates_to_sync[-1]
            total_days = len(dates_to_sync)
        else:
            with SessionLocal() as session:
                if start_date_str and end_date_str:
                    start_date = _parse_yyyy_mm_dd(start_date_str)
                    end_date = _parse_yyyy_mm_dd(end_date_str)
                    if not start_date or not end_date:
                        return _finish_empty_job(started_at, "Неверный формат дат (ожидается YYYY-MM-DD)")
                else:
                    last_date = _get_last_date_in_db(session)
                    start_date = (last_date + timedelta(days=1)) if last_date else get_sync_reference_start()
                    end_date = date.today() - timedelta(days=get_settings().sco_sync_delay_days)

            if start_date > end_date:
                return _finish_empty_job(started_at, None, success=True)

            total_days = _count_days(start_date, end_date)
            dates_to_sync = None

        if total_days == 0:
            return _finish_empty_job(started_at, None, success=True)

        job_id = _create_sync_job(
            started_at, total_days, start_date, end_date,
            retry_of=retry_of_job_id,
            start_date_str=start_date_str or start_date.isoformat(),
            end_date_str=end_date_str or end_date.isoformat(),
        )
        _update_sync_job(job_id, progress_pct=1.0, phase="download")

        with SessionLocal() as _cred_db:
            downloader = ReportDownloader(db=_cred_db)
        failed_dates: list[date] = []
        errors: list[str] = []
        days_loaded = 0
        MAX_CONSECUTIVE = 5

        if retry_dates and dates_to_sync:
            workdays = dates_to_sync
        else:
            workdays = []
            current = start_date
            while current <= end_date:
                workdays.append(current)
                current += timedelta(days=1)

        def _on_day_progress(day: date, success: bool, done: int, total_d: int) -> None:
            download_pct = min(70.0, (done / total_d * 70)) if total_d > 0 else 0
            _update_sync_job(
                job_id,
                processed_days=done,
                days_loaded=days_loaded,
                days_skipped=len(failed_dates),
                progress_pct=max(1.0, download_pct),
                phase="download",
                total_days=total_days,
            )
            logger.info("Загрузка %s: %s (%d/%d)", day, "OK" if success else "FAIL", done, total_d)

        logger.info("=== Фаза загрузки и импорта: %d дней (пошаговый commit) ===", total_days)

        consecutive_fails = 0
        for idx, day in enumerate(workdays):
            if consecutive_fails >= MAX_CONSECUTIVE:
                if retry_indefinitely:
                    pause = 60  # дольше при перегрузке ЕСПП в ночном режиме
                    logger.warning(
                        "ЕСПП: %d ошибок подряд, пауза %ds, продолжаем (режим ночной выгрузки)",
                        consecutive_fails, pause,
                    )
                    time.sleep(pause)
                    consecutive_fails = 0
                    continue
                remaining = workdays[idx:]
                failed_dates.extend(remaining)
                errors.append(
                    f"ЕСПП перегружен: {consecutive_fails} ошибок подряд, "
                    f"отложено {len(remaining)} дн. для дозагрузки"
                )
                logger.warning(
                    "ЕСПП перегружен: %d ошибок подряд, откладываем %d дней",
                    consecutive_fails, len(remaining),
                )
                _dbg("consecutive_fail_threshold", {
                    "consecutive": consecutive_fails,
                    "remaining": len(remaining),
                }, "H2")
                _on_day_progress(day, False, idx, total_days)
                break

            result = downloader.download_day(day)
            if result:
                days_loaded = _import_single_day_and_commit(
                    job_id,
                    result,
                    days_loaded,
                    idx + 1,
                    total_days,
                    len(failed_dates),
                )
                consecutive_fails = 0
            else:
                failed_dates.append(day)
                errors.append(f"{day}: не удалось загрузить")
                consecutive_fails += 1
                if consecutive_fails >= 3:
                    logger.info("Пауза %ds после %d ошибок подряд", CONSECUTIVE_FAIL_PAUSE, consecutive_fails)
                    time.sleep(CONSECUTIVE_FAIL_PAUSE)

            _on_day_progress(day, result is not None, idx + 1, total_days)

        logger.info("=== Синхронизация завершена: %d загружено в БД, %d пропущено, %d ошибок ===",
                     days_loaded, len(failed_dates), len(errors))
        _dbg("download_phase_done", {
            "loaded": days_loaded,
            "failed": len(failed_dates),
            "errors": len(errors),
        }, "H1")

        failed_iso = [d.isoformat() for d in failed_dates]
        has_failures = len(failed_dates) > 0

        _update_sync_job(
            job_id,
            finished_at=datetime.utcnow().isoformat() + "Z",
            days_loaded=days_loaded,
            days_skipped=len(failed_dates),
            progress_pct=100.0,
            success=0 if (days_loaded == 0 and has_failures) else 1,
            errors_json=json.dumps(errors, ensure_ascii=False),
            failed_dates_json=json.dumps(failed_iso, ensure_ascii=False),
            phase="done",
        )

        logger.info(
            "=== СИНХРОНИЗАЦИЯ ЗАВЕРШЕНА: загружено=%d, пропущено=%d, ошибок=%d ===",
            days_loaded, len(failed_dates), len(errors),
        )
        _dbg("run_sync_done", {
            "job_id": job_id, "loaded": days_loaded,
            "failed": len(failed_dates), "errors": len(errors),
        }, "H1")

    except Exception as e:
        logger.exception("=== СИНХРОНИЗАЦИЯ: необработанная ошибка — %s ===", e)
        _dbg("run_sync_exception", {"error": str(e)[:300]}, "H4")
        if job_id is not None:
            try:
                _update_sync_job(
                    job_id,
                    finished_at=datetime.utcnow().isoformat() + "Z",
                    success=0,
                    errors_json=json.dumps([str(e)], ensure_ascii=False),
                    phase="error",
                )
            except Exception:
                pass

    return _job_to_status(_get_last_sync_job())


def _finish_empty_job(started_at: str, error: str | None, success: bool = False) -> dict:
    """Создаёт завершённый ScoSyncJob без загрузок (ошибка валидации или 'данные актуальны')."""
    errors = [error] if error else []
    with SessionLocal() as session:
        job = ScoSyncJob(
            started_at=started_at,
            finished_at=datetime.utcnow().isoformat() + "Z",
            total_days=0,
            processed_days=0,
            days_loaded=0,
            days_skipped=0,
            progress_pct=100.0 if success else 0.0,
            success=1 if success else 0,
            errors_json=json.dumps(errors, ensure_ascii=False),
            failed_dates_json="[]",
            phase="done",
        )
        session.add(job)
        session.commit()
        return _job_to_status(job)


def _daily_metric_to_day_dict(dm: ScoDailyMetric) -> dict:
    """Преобразует ScoDailyMetric в формат day_list для расчёта ScoWeeklySummary."""
    return {
        "date": dm.date_str or "",
        "Входной поток (всего)": dm.input_flow,
        "Входной поток": dm.input_flow,
        "Цифровые сервисы (всего)": dm.digital_services,
        "Цифровые сервисы": dm.digital_services,
        "Роботы": dm.robots,
        "Чат-боты": dm.chatbots,
        "АС ОЗ": dm.asoz,
        "не АС ОЗ": dm.not_asoz,
        "Цифровые сервисы АС ОЗ": dm.asoz_digital,
        "Цифровые сервисы не АС ОЗ": dm.not_asoz_digital,
        "Самостоятельность": dm.self_resolved,
    }


def _import_single_day_and_commit(
    job_id: int,
    path: Path,
    days_loaded: int,
    days_so_far: int,
    total_days: int,
    failed_count: int,
) -> int:
    """
    Агрегирует CSV, вставляет ScoDailyMetric в БД, пересчитывает ScoWeeklySummary, делает commit.
    Возвращает обновлённый days_loaded (+1 если день добавлен).
    """
    day_data = aggregate_csv(path)
    if not day_data:
        return days_loaded

    d = _parse_date_str(str(day_data.get("date", "")))
    if not d:
        return days_loaded

    week_start = d - timedelta(days=d.weekday())
    date_str = str(day_data.get("date", ""))

    with SessionLocal() as session:
        week = ensure_week_period(session, week_start)
        existing = (
            session.query(ScoDailyMetric.date_str)
            .filter_by(week_id=week.id, date_str=date_str)
            .first()
        )
        if existing:
            _recompute_weekly_summaries(session, week)
            session.commit()
            return days_loaded

        dm = ScoDailyMetric(
            week_id=week.id,
            date_str=date_str,
            input_flow=safe_float(day_data.get("Входной поток (всего)") or day_data.get("Входной поток")),
            digital_services=safe_float(day_data.get("Цифровые сервисы (всего)") or day_data.get("Цифровые сервисы")),
            robots=safe_float(day_data.get("Роботы")),
            chatbots=safe_float(day_data.get("Чат-боты")),
            asoz=safe_float(day_data.get("АС ОЗ")),
            not_asoz=safe_float(day_data.get("не АС ОЗ")),
            asoz_digital=safe_float(day_data.get("Цифровые сервисы АС ОЗ")),
            not_asoz_digital=safe_float(day_data.get("Цифровые сервисы не АС ОЗ")),
            self_resolved=safe_float(day_data.get("Самостоятельность")),
        )
        session.add(dm)
        _recompute_weekly_summaries(session, week)
        session.commit()

    new_loaded = days_loaded + 1
    import_pct = 75.0 + (days_so_far / max(total_days, 1) * 20.0)
    _update_sync_job(
        job_id,
        processed_days=days_so_far,
        days_loaded=new_loaded,
        days_skipped=failed_count,
        progress_pct=min(95.0, import_pct),
        phase="import",
    )
    return new_loaded


def _recompute_weekly_summaries(session: Session, week: ScoWeekPeriod) -> None:
    """Пересчитывает ScoWeeklySummary по всем ScoDailyMetric недели из БД."""
    rows = session.query(ScoDailyMetric).filter_by(week_id=week.id).all()
    day_list = [_daily_metric_to_day_dict(r) for r in rows]
    if not day_list:
        return

    session.query(ScoWeeklySummary).filter_by(week_id=week.id).delete()

    total_flow = sum(float(d.get("Входной поток (всего)") or d.get("Входной поток") or 0) for d in day_list)
    total_digital = sum(float(d.get("Цифровые сервисы (всего)") or d.get("Цифровые сервисы") or 0) for d in day_list)
    total_robots = sum(float(d.get("Роботы") or 0) for d in day_list)
    total_chatbots = sum(float(d.get("Чат-боты") or 0) for d in day_list)
    total_asoz = sum(float(d.get("АС ОЗ") or 0) for d in day_list)
    total_not_asoz = sum(float(d.get("не АС ОЗ") or 0) for d in day_list)
    total_asoz_digital = sum(float(d.get("Цифровые сервисы АС ОЗ") or 0) for d in day_list)
    total_not_asoz_digital = sum(float(d.get("Цифровые сервисы не АС ОЗ") or 0) for d in day_list)
    total_self = sum(float(d.get("Самостоятельность") or 0) for d in day_list)

    weekly = {
        "Входной поток (всего)": total_flow,
        "Цифровые сервисы (всего)": total_digital,
        "Процент цифровых сервисов": total_digital / total_flow if total_flow else 0,
        "Процент роботов": total_robots / total_flow if total_flow else 0,
        "Процент чат-ботов": total_chatbots / total_flow if total_flow else 0,
        "Процент АС ОЗ": total_asoz_digital / total_asoz if total_asoz else 0,
        "Процент не АС ОЗ": total_not_asoz_digital / total_not_asoz if total_not_asoz else 0,
        "Процент самостоятельности": total_self / total_digital if total_digital else 0,
        "Роботы": total_robots,
        "Чат-боты": total_chatbots,
        "АС ОЗ": total_asoz,
        "не АС ОЗ": total_not_asoz,
        "Цифровые сервисы АС ОЗ": total_asoz_digital,
        "Цифровые сервисы не АС ОЗ": total_not_asoz_digital,
        "Самостоятельность": total_self,
    }

    for metric_name, value in weekly.items():
        if value is not None:
            ws = ScoWeeklySummary(week_id=week.id, metric_name=metric_name, value=safe_float(value))
            session.add(ws)


def run_sync_auto_24h(
    start_date_str: str | None = None,
    end_date_str: str | None = None,
    duration_hours: float = 24.0,
    interval_minutes: int = 30,
) -> None:
    """
    Запускает синхронизацию в авторежиме на указанную длительность (по умолчанию 24 ч).
    При неудаче (0 загружено) ждёт interval_minutes и повторяет попытку.
    Завершается при успехе, отсутствии данных или истечении duration_hours.
    """
    import time

    interval = interval_minutes or get_settings().sco_sync_auto_24h_interval_minutes
    deadline = time.time() + duration_hours * 3600
    attempt = 0

    logger.info("=== АВТО-ВЫГРУЗКА: старт на %.1f ч, интервал %d мин ===", duration_hours, interval)

    while time.time() < deadline:
        attempt += 1
        result = run_sync(start_date_str, end_date_str)
        loaded = result.get("days_loaded", 0)
        success = result.get("success", False)
        failed = result.get("days_skipped", 0)

        if loaded > 0 or (success and failed == 0):
            logger.info("=== АВТО-ВЫГРУЗКА: успех за попытку #%d, загружено %d дн. ===", attempt, loaded)
            return

        if success and loaded == 0 and failed == 0:
            logger.info("=== АВТО-ВЫГРУЗКА: данных для загрузки нет ===")
            return

        remaining = (deadline - time.time()) / 60
        logger.warning(
            "=== АВТО-ВЫГРУЗКА: попытка #%d — 0 загружено, повтор через %d мин (осталось %.0f мин) ===",
            attempt, interval, remaining,
        )
        time.sleep(interval * 60)

    logger.info("=== АВТО-ВЫГРУЗКА: завершено по таймауту после %d попыток ===", attempt)


def run_sync_overnight(
    duration_hours: float = 24.0,
    interval_minutes: int = 30,
) -> None:
    """
    Ночной режим: трёхфазная загрузка (CSV 2026, CSV 2025, Quality) с авто-retry при ошибках.
    После run_sync с failed_dates автоматически вызывает retry_failed через interval_minutes.
    Фаза 3: run_quality_sync (Quality, Timeliness, Dynamics) с retry при ошибках.
    """
    import time

    interval = interval_minutes or get_settings().sco_sync_auto_24h_interval_minutes
    deadline = time.time() + duration_hours * 3600
    yesterday = date.today() - timedelta(days=1)

    logger.info("=== НОЧНАЯ ВЫГРУЗКА: старт на %.1f ч, интервал %d мин ===", duration_hours, interval)

    reference_start = get_sync_reference_start()
    current_year = date.today().year
    year_end = min(date(current_year, 12, 31), yesterday)
    phases = [
        (f"Фаза 1: {current_year}", reference_start.isoformat(), year_end.isoformat()),
        (f"Фаза 2: {current_year - 1}", f"{current_year - 1}-01-01", f"{current_year - 1}-12-31"),
    ]

    for phase_name, start_str, end_str in phases:
        if time.time() >= deadline:
            logger.info("=== НОЧНАЯ ВЫГРУЗКА: таймаут до начала %s ===", phase_name)
            return

        logger.info("=== НОЧНАЯ ВЫГРУЗКА: %s (%s — %s) ===", phase_name, start_str, end_str)

        while time.time() < deadline:
            result = run_sync(start_str, end_str, retry_indefinitely=True)
            failed = result.get("failed_dates") or []

            if not failed:
                logger.info("=== НОЧНАЯ ВЫГРУЗКА: %s завершена успешно ===", phase_name)
                break

            remaining = (deadline - time.time()) / 60
            logger.warning(
                "=== НОЧНАЯ ВЫГРУЗКА: %s — %d дней не загружено, дозагрузка через %d мин (осталось %.0f мин) ===",
                phase_name, len(failed), interval, remaining,
            )
            sleep_sec = min(interval * 60, max(0, deadline - time.time()))
            if sleep_sec > 0:
                time.sleep(sleep_sec)

            if time.time() >= deadline:
                logger.info("=== НОЧНАЯ ВЫГРУЗКА: таймаут при дозагрузке %s ===", phase_name)
                return

            retry_result = retry_failed(retry_indefinitely=True)
            if retry_result.get("failed_count") == 0 and "message" in retry_result:
                logger.warning("=== НОЧНАЯ ВЫГРУЗКА: retry_failed не нашёл задачу, повтор run_sync ===")
                continue
            failed = retry_result.get("failed_dates") or []
            if not failed:
                logger.info("=== НОЧНАЯ ВЫГРУЗКА: %s завершена после дозагрузки ===", phase_name)
                break
        else:
            logger.info("=== НОЧНАЯ ВЫГРУЗКА: таймаут в %s ===", phase_name)
            return

    # Фаза 3: синхронизация отчётов качества (Quality, Timeliness, Dynamics)
    phase_name = "Фаза 3: Quality"
    if time.time() >= deadline:
        logger.info("=== НОЧНАЯ ВЫГРУЗКА: таймаут до начала %s ===", phase_name)
        return

    logger.info("=== НОЧНАЯ ВЫГРУЗКА: %s (авто-диапазон) ===", phase_name)

    while time.time() < deadline:
        result = run_quality_sync()
        success = result.get("success", False)
        weeks_skipped = result.get("weeks_skipped") or 0
        errors = result.get("errors") or []
        all_skip_only = errors and all("пропуск" in str(e) for e in errors)
        need_retry = not success or (weeks_skipped > 0 and not all_skip_only)

        if not need_retry:
            logger.info("=== НОЧНАЯ ВЫГРУЗКА: %s завершена успешно ===", phase_name)
            break

        remaining = (deadline - time.time()) / 60
        logger.warning(
            "=== НОЧНАЯ ВЫГРУЗКА: %s — ошибок %d, повтор через %d мин (осталось %.0f мин) ===",
            phase_name, weeks_skipped, interval, remaining,
        )
        sleep_sec = min(interval * 60, max(0, deadline - time.time()))
        if sleep_sec > 0:
            time.sleep(sleep_sec)

        if time.time() >= deadline:
            logger.info("=== НОЧНАЯ ВЫГРУЗКА: таймаут при дозагрузке %s ===", phase_name)
            break
    else:
        logger.info("=== НОЧНАЯ ВЫГРУЗКА: таймаут в %s ===", phase_name)

    logger.info("=== НОЧНАЯ ВЫГРУЗКА: завершена ===")


def retry_failed(job_id: int | None = None, retry_indefinitely: bool = False) -> dict:
    """
    Дозагрузка проваленных дней.
    Если job_id не указан, берёт последний ScoSyncJob с непустым failed_dates_json.
    retry_indefinitely: при 5 ошибках подряд — пауза и продолжение вместо выхода.
    """
    with SessionLocal() as session:
        if job_id:
            source_job = session.get(ScoSyncJob, job_id)
        else:
            source_job = (
                session.query(ScoSyncJob)
                .filter(ScoSyncJob.failed_dates_json != "[]", ScoSyncJob.failed_dates_json.isnot(None))
                .order_by(ScoSyncJob.id.desc())
                .first()
            )

        if not source_job:
            return {"message": "Нет задач для дозагрузки", "failed_count": 0}

        try:
            failed = json.loads(source_job.failed_dates_json or "[]")
        except Exception:
            failed = []

        if not failed:
            return {"message": "Нет пропущенных дней", "failed_count": 0}

        source_id = source_job.id

    logger.info("=== ДОЗАГРУЗКА: %d дней из ScoSyncJob #%s ===", len(failed), source_id)
    return run_sync(retry_dates=failed, retry_of_job_id=source_id, retry_indefinitely=retry_indefinitely)


def find_missing_days() -> dict:
    """
    Возвращает дни без данных с sync_reference_start до вчера (все дни, включая выходные).
    Формат по плану: gaps, total, from, to + last_existing_date для дефолта «С».
    """
    reference_start = get_sync_reference_start()

    with SessionLocal() as session:
        rows = session.query(ScoDailyMetric.date_str).distinct().all()
        existing = {_parse_date_str(r[0]) for r in rows if r[0]}
        existing = {d for d in existing if d is not None}

    yesterday = date.today() - timedelta(days=1)
    last_existing = max(existing) if existing else None

    missing: list[date] = []
    current = reference_start
    while current <= yesterday:
        if current not in existing:
            missing.append(current)
        current += timedelta(days=1)

    gaps_iso = [d.isoformat() for d in missing]
    first = missing[0] if missing else None
    last = missing[-1] if missing else None

    return {
        "gaps": gaps_iso,
        "total": len(missing),
        "from": reference_start.isoformat(),
        "to": yesterday.isoformat(),
        "last_existing_date": last_existing.isoformat() if last_existing else None,
        "first_missing": first.isoformat() if first else None,
        "last_missing": last.isoformat() if last else None,
    }


def _job_to_status(job: ScoSyncJob | None) -> dict:
    if job is None:
        return {
            "job_id": None,
            "started_at": None,
            "finished_at": None,
            "updated_at": None,
            "total_days": 0,
            "processed_days": 0,
            "days_loaded": 0,
            "days_skipped": 0,
            "progress_pct": 0.0,
            "errors": [],
            "success": False,
            "failed_dates": [],
            "phase": "idle",
            "retry_of_job_id": None,
            "start_date": None,
            "end_date": None,
        }
    try:
        err_list = json.loads(job.errors_json or "[]")
    except Exception:
        err_list = []
    try:
        failed_list = json.loads(job.failed_dates_json or "[]")
    except Exception:
        failed_list = []
    return {
        "job_id": job.id,
        "started_at": job.started_at,
        "finished_at": job.finished_at,
        "updated_at": getattr(job, "updated_at", None),
        "total_days": job.total_days or 0,
        "processed_days": job.processed_days or 0,
        "days_loaded": job.days_loaded or 0,
        "days_skipped": job.days_skipped or 0,
        "progress_pct": job.progress_pct or 0.0,
        "errors": err_list,
        "success": bool(job.success),
        "failed_dates": failed_list,
        "start_date": getattr(job, "start_date", None),
        "end_date": getattr(job, "end_date", None),
        "phase": getattr(job, "phase", None) or "unknown",
        "retry_of_job_id": getattr(job, "retry_of_job_id", None),
    }


STALE_JOB_MINUTES = 10


def _parse_iso_to_ts(iso: str | None) -> float | None:
    """Парсит ISO datetime в Unix timestamp."""
    if not iso:
        return None
    try:
        s = str(iso).replace("Z", "+00:00")
        dt = datetime.fromisoformat(s)
        return dt.timestamp()
    except (ValueError, TypeError):
        return None


def _mark_job_interrupted(job_id: int, reason: str = "Задача прервана") -> None:
    """Помечает ScoSyncJob как прерванную."""
    now_iso = datetime.utcnow().isoformat() + "Z"
    _update_sync_job(
        job_id,
        finished_at=now_iso,
        phase="interrupted",
        success=0,
        errors_json=json.dumps([reason], ensure_ascii=False),
    )


def interrupt_sync_job(job_id: int) -> bool:
    """
    Помечает задачу как прерванную по запросу пользователя.
    Возвращает True, если задача была активна и помечена; False, если уже завершена или не найдена.
    """
    with SessionLocal() as session:
        job = session.get(ScoSyncJob, job_id)
        if job is None or job.finished_at is not None:
            return False
        session.expire(job)
    _mark_job_interrupted(job_id, "Пользователь счёл задачу прерванной")
    return True


def cleanup_zombie_jobs() -> int:
    """
    Помечает все незавершённые ScoSyncJob как прерванные (при перезапуске сервера).
    Возвращает количество обновлённых задач.
    """
    count = 0
    with SessionLocal() as session:
        zombies = session.query(ScoSyncJob).filter(ScoSyncJob.finished_at.is_(None)).all()
        now_iso = datetime.utcnow().isoformat() + "Z"
        for job in zombies:
            job.finished_at = now_iso
            job.phase = "interrupted"
            job.success = 0
            err = json.loads(job.errors_json or "[]")
            if "Задача прервана перезапуском сервера" not in (err or []):
                err = (err or []) + ["Задача прервана перезапуском сервера"]
            job.errors_json = json.dumps(err, ensure_ascii=False)
            if hasattr(job, "updated_at"):
                job.updated_at = now_iso
            count += 1
        if count:
            session.commit()
            logger.info("cleanup_zombie_jobs: помечено %d зависших задач", count)
    return count


def is_csv_sync_active() -> bool:
    """True если есть активная (не завершённая) задача синхронизации CSV."""
    with SessionLocal() as session:
        job = (
            session.query(ScoSyncJob)
            .filter(or_(ScoSyncJob.job_type == "csv", ScoSyncJob.job_type.is_(None)))
            .order_by(ScoSyncJob.id.desc())
            .first()
        )
        if job is None:
            return False
        return bool(job.started_at and not job.finished_at)


def _get_last_sync_job() -> ScoSyncJob | None:
    with SessionLocal() as session:
        job = session.query(ScoSyncJob).order_by(ScoSyncJob.id.desc()).first()
        if job is None:
            return None
        if job.finished_at is not None:
            return job
        ts = _parse_iso_to_ts(getattr(job, "updated_at", None) or job.started_at)
        if ts and (time.time() - ts) > STALE_JOB_MINUTES * 60:
            job_id = job.id
            session.expire(job)
            _mark_job_interrupted(job_id, "Задача зависла (нет обновлений >10 мин)")
            session.expire_all()
            return session.query(ScoSyncJob).get(job_id)
        return job


def _cumulative_days_loaded(job: ScoSyncJob | None, session) -> int:
    """Суммирует days_loaded по цепочке retry (основная задача + дозагрузки)."""
    if job is None:
        return 0
    total = job.days_loaded or 0
    parent_id = getattr(job, "retry_of_job_id", None)
    while parent_id:
        parent = session.query(ScoSyncJob).get(parent_id)
        if parent is None:
            break
        total += parent.days_loaded or 0
        parent_id = getattr(parent, "retry_of_job_id", None)
    return total


def get_sync_status() -> dict:
    job = _get_last_sync_job()
    status = _job_to_status(job)
    if job and getattr(job, "retry_of_job_id", None):
        with SessionLocal() as session:
            status["days_loaded"] = _cumulative_days_loaded(job, session)
    return status
