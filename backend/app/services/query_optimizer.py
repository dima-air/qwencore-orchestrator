"""
@file: query_optimizer.py
@description: Оптимизированные SQLAlchemy-запросы (eager loading, агрегаты)
              и Redis-кеш для тяжёлых выборок.
@created: 2026-04-08
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta
from typing import Any, Callable

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app import models
from app.models.scenario_run import ScenarioRun

logger = logging.getLogger(__name__)


# ═════════════════════════════════════════════════════════════════════════════
# QueryOptimizer — оптимизированные запросы без N+1
# ═════════════════════════════════════════════════════════════════════════════


class QueryOptimizer:
    """
    Централизованные оптимизированные запросы.
    Все методы принимают синхронную SQLAlchemy Session (psycopg2 / pysqlite).
    Eager loading через selectinload/joinedload минимизирует число SQL-запросов.
    """

    # ── ScenarioDefinition ───────────────────────────────────────────────────

    @staticmethod
    def get_scenario_with_meta(
        db: Session, slug: str
    ) -> models.ScenarioDefinition | None:
        """
        Сценарий + связанный пользователь за один SELECT.
        Используется в builder-эндпоинтах и catalog-роутере.
        """
        stmt = (
            select(models.ScenarioDefinition)
            .options(joinedload(models.ScenarioDefinition.user))
            .where(models.ScenarioDefinition.slug == slug)
            .where(models.ScenarioDefinition.is_active.is_(True))
        )
        return db.execute(stmt).scalars().first()

    @staticmethod
    def list_active_scenarios(
        db: Session,
        source: str | None = None,
        limit: int = 200,
    ) -> list[models.ScenarioDefinition]:
        """Список активных сценариев с опциональной фильтрацией по source."""
        stmt = select(models.ScenarioDefinition).where(
            models.ScenarioDefinition.is_active.is_(True)
        )
        if source:
            stmt = stmt.where(models.ScenarioDefinition.source == source)
        stmt = stmt.order_by(models.ScenarioDefinition.created_at.desc()).limit(limit)
        return list(db.execute(stmt).scalars().all())

    # ── ScenarioRun ──────────────────────────────────────────────────────────

    @staticmethod
    def get_active_runs(db: Session, limit: int = 100) -> list[ScenarioRun]:
        """
        Активные запуски (queued/running) с eager-подгрузкой пользователя.
        Избегает N+1 при рендеринге списка в AdminMonitoringView.
        """
        stmt = (
            select(ScenarioRun)
            .options(joinedload(ScenarioRun.user))
            .where(ScenarioRun.status.in_(["queued", "running"]))
            .order_by(ScenarioRun.created_at.desc())
            .limit(limit)
        )
        return list(db.execute(stmt).scalars().all())

    @staticmethod
    def get_scenario_stats(
        db: Session, days: int = 30
    ) -> list[dict[str, Any]]:
        """
        Агрегированная статистика по slug: число запусков, успехи.
        Делегирует к get_scenario_stats_raw — переносимая версия.
        """
        return QueryOptimizer.get_scenario_stats_raw(db, days=days)

    @staticmethod
    def get_scenario_stats_raw(
        db: Session, days: int = 30
    ) -> list[dict[str, Any]]:
        """
        Агрегированная статистика через func.count с ручным подсчётом успехов.
        Portable-версия (SQLite + PostgreSQL).
        """
        cutoff = datetime.now(UTC) - timedelta(days=days)

        # Группировка по slug + status
        stmt = (
            select(
                ScenarioRun.scenario_slug,
                ScenarioRun.status,
                func.count(ScenarioRun.id).label("cnt"),
            )
            .where(ScenarioRun.created_at >= cutoff)
            .group_by(ScenarioRun.scenario_slug, ScenarioRun.status)
        )
        rows = db.execute(stmt).all()

        aggregated: dict[str, dict[str, Any]] = {}
        for slug, status, cnt in rows:
            if slug not in aggregated:
                aggregated[slug] = {"scenario_slug": slug, "total_runs": 0, "success_count": 0}
            aggregated[slug]["total_runs"] += cnt
            if status == "success":
                aggregated[slug]["success_count"] = cnt

        return list(aggregated.values())


# ═════════════════════════════════════════════════════════════════════════════
# QueryCache — Redis-кеш для дорогих запросов
# ═════════════════════════════════════════════════════════════════════════════


class QueryCache:
    """
    Тонкая обёртка над redis для кеширования результатов запросов.
    При недоступном Redis прозрачно деградирует: compute_fn вызывается напрямую.
    """

    def __init__(self, redis_url: str) -> None:
        self._redis_url = redis_url
        self._client: Any | None = None

    def _get_client(self) -> Any | None:
        if self._client is not None:
            return self._client
        try:
            import redis as _redis  # noqa: PLC0415

            self._client = _redis.from_url(self._redis_url, decode_responses=True)
            return self._client
        except Exception as exc:  # pragma: no cover
            logger.debug("QueryCache: Redis недоступен (%s), кеш отключён", exc)
            return None

    def get_or_compute(
        self,
        key: str,
        compute_fn: Callable[[], Any],
        ttl: int = 300,
    ) -> Any:
        """
        Вернуть закешированное значение или вычислить и закешировать.

        Args:
            key: Уникальный ключ кеша (без префикса).
            compute_fn: Синхронная функция без аргументов.
            ttl: Время жизни кеша в секундах (default 5 мин).
        """
        client = self._get_client()
        cache_key = f"query_cache:{key}"

        if client:
            try:
                cached = client.get(cache_key)
                if cached is not None:
                    return json.loads(cached)
            except Exception as exc:  # pragma: no cover
                logger.debug("QueryCache GET error: %s", exc)

        result = compute_fn()

        if client:
            try:
                client.setex(cache_key, ttl, json.dumps(result, default=str))
            except Exception as exc:  # pragma: no cover
                logger.debug("QueryCache SET error: %s", exc)

        return result

    def invalidate(self, pattern: str) -> int:
        """
        Удаляет все ключи кеша, совпадающие с паттерном.
        Возвращает число удалённых ключей (0 при ошибке или отсутствии Redis).
        """
        client = self._get_client()
        if not client:
            return 0
        try:
            keys = client.keys(f"query_cache:{pattern}*")
            if keys:
                return client.delete(*keys)
        except Exception as exc:  # pragma: no cover
            logger.debug("QueryCache invalidate error: %s", exc)
        return 0


# Синглтон кеша — инициализируется при первом обращении
_cache_instance: QueryCache | None = None


def get_query_cache() -> QueryCache:
    """Возвращает синглтон QueryCache, используя REDIS_URL из Settings."""
    global _cache_instance  # noqa: PLW0603
    if _cache_instance is None:
        from app.core.config import get_settings  # noqa: PLC0415

        settings = get_settings()
        _cache_instance = QueryCache(settings.celery_broker_url)
    return _cache_instance
