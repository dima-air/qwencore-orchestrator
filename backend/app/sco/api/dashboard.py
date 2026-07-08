"""
@file: dashboard.py
@description: Роутер эндпоинтов дашборда
@dependencies: FastAPI, db_repository
@created: 2025-03-17
"""

from typing import Literal

from fastapi import APIRouter, Query

from app.sco.services.db_repository import (
    get_digital_services_data,
    get_overview_data,
    get_quality_data,
    get_quality_extended_data,
    get_quantity_data,
    get_session,
    get_trends_data,
)

router = APIRouter()


def _resolve_period_param(period: str | None, week_id: int | None) -> str | None:
    """Формирует period для репозитория: period или week:{week_id}."""
    if period:
        return period
    if week_id:
        return f"week:{week_id}"
    return None


@router.get("/overview")
async def get_overview(
    week_id: int | None = Query(None, description="ID недели (устаревший, используйте period)"),
    period: str | None = Query(None, description="week:1 | month:2025-01 | quarter:2025-Q1 | year:2025"),
):
    """Сводные метрики для главного экрана."""
    with get_session() as session:
        data = get_overview_data(session, period=_resolve_period_param(period, week_id))
    return data


@router.get("/quality")
async def get_quality(
    week_id: int | None = Query(None, description="ID недели"),
    period: str | None = Query(None, description="week:1 | month:2025-01 | quarter:2025-Q1 | year:2025"),
):
    """Качественные показатели по рабочим группам."""
    with get_session() as session:
        data = get_quality_data(session, period=_resolve_period_param(period, week_id))
    return data


@router.get("/quality-extended")
async def get_quality_extended(
    week_id: int | None = Query(None, description="ID недели"),
    period: str | None = Query(None, description="week:1 | month:2025-01 | quarter:2025-Q1 | year:2025"),
):
    """Расширенные качественные показатели (оценки, жалобы, возвраты)."""
    with get_session() as session:
        data = get_quality_extended_data(session, period=_resolve_period_param(period, week_id))
    return data


@router.get("/quantity")
async def get_quantity(
    week_id: int | None = Query(None, description="ID недели"),
    period: str | None = Query(None, description="week:1 | month:2025-01 | quarter:2025-Q1 | year:2025"),
):
    """Количественные показатели, динамика входного потока."""
    with get_session() as session:
        data = get_quantity_data(session, period=_resolve_period_param(period, week_id))
    return data


@router.get("/digital-services")
async def get_digital_services(
    week_id: int | None = Query(None, description="ID недели"),
    period: str | None = Query(None, description="week:1 | month:2025-01 | quarter:2025-Q1 | year:2025"),
):
    """Показатели цифровых сервисов (роботы, чат-боты)."""
    with get_session() as session:
        data = get_digital_services_data(session, period=_resolve_period_param(period, week_id))
    return data


TREND_METRICS = Literal[
    "total_flow", "automation_pct", "digital_pct", "robots_pct", "chatbots_pct",
    "asoz_pct", "not_asoz_pct", "self_pct", "quality_level_pct", "avg_resolution_time_hours",
    "timeliness_pct", "operativity_pct", "independence_pct",
    "complaints", "returns", "excellent_count", "good_count", "bad_count",
]


@router.get("/trends")
async def get_trends(
    metric: TREND_METRICS = Query(..., description="total_flow, automation_pct, quality_level_pct, ..."),
    weeks: int = Query(12, ge=1, le=52, description="Количество недель"),
    period: str | None = Query(None, description="week:1 | month:2025-01 | quarter:2025-Q1 | year:2025 — фильтр по периоду"),
):
    """Данные по метрике за N недель для графиков трендов. При period — недели вокруг выбранного периода."""
    with get_session() as session:
        data = get_trends_data(session, metric, weeks, period)
    return data
