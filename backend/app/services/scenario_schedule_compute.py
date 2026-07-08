"""
@file: scenario_schedule_compute.py
@description: Вычисление next_run_at для cron / interval / one-time (UTC).
@dependencies: croniter, zoneinfo
@created: 2026-04-13
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from croniter import croniter

logger = logging.getLogger(__name__)


def _utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def resolve_tz(name: str) -> ZoneInfo:
    n = (name or "").strip() or "UTC"
    try:
        return ZoneInfo(n)
    except ZoneInfoNotFoundError:
        logger.warning("Неизвестная таймзона %s, используем UTC", n)
        return ZoneInfo("UTC")


def compute_next_cron(
    cron_expr: str,
    *,
    tz_name: str,
    after_utc: datetime | None = None,
) -> datetime:
    """Следующее срабатывание cron после ``after_utc`` (по умолчанию — сейчас)."""
    expr = (cron_expr or "").strip()
    if not expr:
        raise ValueError("Пустое cron-выражение")
    tz = resolve_tz(tz_name)
    base = _utc(after_utc or datetime.now(UTC)).astimezone(tz)
    itr = croniter(expr, base)
    nxt = itr.get_next(datetime)
    if nxt.tzinfo is None:
        nxt = nxt.replace(tzinfo=tz)
    return _utc(nxt)


def compute_next_interval(
    interval_seconds: int,
    *,
    last_run_at: datetime | None,
    anchor_utc: datetime | None = None,
) -> datetime:
    """Следующий запуск для интервала (от last_run_at или от anchor)."""
    sec = int(interval_seconds)
    if sec < 60:
        raise ValueError("interval_seconds должен быть >= 60")
    now = _utc(anchor_utc or datetime.now(UTC))
    if last_run_at is None:
        return now + timedelta(seconds=sec)
    last = _utc(last_run_at)
    return last + timedelta(seconds=sec)


def preview_cron_next(
    cron_expr: str,
    *,
    tz_name: str,
    count: int = 5,
    after_utc: datetime | None = None,
) -> list[datetime]:
    """N ближайших моментов cron (UTC)."""
    expr = (cron_expr or "").strip()
    if not expr:
        return []
    tz = resolve_tz(tz_name)
    base = _utc(after_utc or datetime.now(UTC)).astimezone(tz)
    itr = croniter(expr, base)
    out: list[datetime] = []
    n = max(1, min(32, count))
    for _ in range(n):
        nxt = itr.get_next(datetime)
        if nxt.tzinfo is None:
            nxt = nxt.replace(tzinfo=tz)
        out.append(_utc(nxt))
    return out
