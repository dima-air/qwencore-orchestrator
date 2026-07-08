"""
@file: metrics.py
@description: Prometheus-метрики SmartLMS.
              Требует optional-extra [monitoring]: prometheus_client.
              При отсутствии библиотеки заменяется заглушками-noop,
              чтобы импорт не падал в bare-окружении.
@created: 2026-04-08
"""

from __future__ import annotations

import logging
import time
from functools import wraps
from typing import Any, Callable

logger = logging.getLogger(__name__)

# ── Опциональный импорт prometheus_client ────────────────────────────────────
try:
    from prometheus_client import (
        REGISTRY,
        Counter,
        Gauge,
        Histogram,
        Summary,
        generate_latest,
        CONTENT_TYPE_LATEST,
    )

    _PROMETHEUS_OK = True
except ImportError:  # pragma: no cover
    _PROMETHEUS_OK = False
    logger.info(
        "prometheus_client не установлен. Метрики недоступны. "
        "Установите extra [monitoring]: pip install 'smartlms[monitoring]'"
    )

    # ── Noop-заглушки ─────────────────────────────────────────────────────────
    class _Noop:
        """Молчащий noop для любого вызова метрики."""

        def labels(self, **_: Any) -> "_Noop":
            return self

        def inc(self, _: float = 1) -> None: ...
        def observe(self, _: float) -> None: ...
        def set(self, _: float) -> None: ...

    def Counter(*_: Any, **__: Any) -> _Noop:  # type: ignore[misc]
        return _Noop()

    def Histogram(*_: Any, **__: Any) -> _Noop:  # type: ignore[misc]
        return _Noop()

    def Gauge(*_: Any, **__: Any) -> _Noop:  # type: ignore[misc]
        return _Noop()

    def Summary(*_: Any, **__: Any) -> _Noop:  # type: ignore[misc]
        return _Noop()

    REGISTRY = None  # type: ignore[assignment]
    CONTENT_TYPE_LATEST = "text/plain; version=0.0.4; charset=utf-8"

    def generate_latest(_: Any = None) -> bytes:  # type: ignore[misc]
        return b"# prometheus_client not installed\n"


# ═════════════════════════════════════════════════════════════════════════════
# Счётчики
# ═════════════════════════════════════════════════════════════════════════════

scenario_runs_total = Counter(
    "smartlms_scenario_runs_total",
    "Total number of scenario runs",
    ["slug", "status", "scenario_type"],
)

robin_imports_total = Counter(
    "smartlms_robin_imports_total",
    "Total Robin imports",
    ["status", "compatibility_level"],  # high / medium / low
)

api_requests_total = Counter(
    "smartlms_api_requests_total",
    "Total API requests",
    ["method", "endpoint", "status_code"],
)

orchestrator_tasks_total = Counter(
    "smartlms_orchestrator_tasks_total",
    "Total orchestrator tasks",
    ["execution_mode", "status"],
)

orchestrator_submit_http_errors_total = Counter(
    "smartlms_orchestrator_submit_http_errors_total",
    "Orchestrator submit rejected or failed before enqueue (HTTPException from dispatch/validation)",
    ["scenario_slug", "status_code"],
)

orchestrator_batch_submits_total = Counter(
    "smartlms_orchestrator_batch_submits_total",
    "POST /api/orchestrator/submit/batch completed (HTTP 200)",
    ["strategy", "item_count_bucket"],
)

orchestrator_batch_canvas_applies_total = Counter(
    "smartlms_orchestrator_batch_canvas_applies_total",
    "Celery canvas enqueue succeeded for orchestrator batch (chain, group, or chord)",
    ["canvas"],
)

orchestrator_batch_sequential_http_block_seconds = Histogram(
    "smartlms_orchestrator_batch_sequential_http_block_seconds",
    "Time the HTTP handler blocks in sequential batch waiting for the previous Celery task (per gap)",
    buckets=(0.5, 1, 2, 5, 10, 30, 60, 120, 300, 600, 1800, 3600),
)

orchestrator_queue_wait_seconds = Histogram(
    "smartlms_orchestrator_queue_wait_seconds",
    "Time from ScenarioRun.created_at to worker start (status queued→running)",
    ["trigger"],
    buckets=(0.25, 1, 2, 5, 10, 30, 60, 120, 300, 600, 1800, 3600),
)

orchestrator_queue_sla_exceeded_total = Counter(
    "smartlms_orchestrator_queue_sla_exceeded_total",
    "Orchestrator runs where queue wait exceeded orchestrator_queue_sla_seconds",
)

# ═════════════════════════════════════════════════════════════════════════════
# Гистограммы
# ═════════════════════════════════════════════════════════════════════════════

scenario_duration_seconds = Histogram(
    "smartlms_scenario_duration_seconds",
    "Scenario execution duration",
    ["slug", "scenario_type"],
    buckets=(1, 5, 10, 30, 60, 120, 300, 600, 1800, 3600),
)

api_request_duration_seconds = Histogram(
    "smartlms_api_request_duration_seconds",
    "API request duration",
    ["method", "endpoint"],
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10),
)

robin_transpile_duration_seconds = Histogram(
    "smartlms_robin_transpile_duration_seconds",
    "Robin transpilation duration",
    buckets=(0.1, 0.5, 1, 2, 5, 10, 30),
)

# ═════════════════════════════════════════════════════════════════════════════
# Gauges
# ═════════════════════════════════════════════════════════════════════════════

active_browser_sessions = Gauge(
    "smartlms_active_browser_sessions",
    "Current active browser sessions",
    ["execution_mode"],
)

orchestrator_queue_depth = Gauge(
    "smartlms_orchestrator_queue_depth",
    "Current orchestrator queue depth",
    ["queue_name"],
)

orchestrator_queued_over_sla = Gauge(
    "smartlms_orchestrator_queued_over_sla",
    "Count of orchestrator ScenarioRuns in status=queued older than the SLA threshold "
    "(aligned with GET /api/orchestrator/health queued_over_sla_count)",
)

orchestrator_queue_sla_threshold_seconds = Gauge(
    "smartlms_orchestrator_queue_sla_threshold_seconds",
    "Effective queue SLA threshold in seconds (orchestrator.queue_sla_sec / env)",
)

scheduled_jobs_total = Counter(
    "smartlms_scheduled_jobs_total",
    "Scheduled scenario runs enqueued by the scheduler poller",
    ["status"],
)

scheduled_jobs_failed = Counter(
    "smartlms_scheduled_jobs_failed_total",
    "Scheduler poller failures (enqueue or DB)",
)

schedule_lag_seconds = Gauge(
    "smartlms_schedule_lag_seconds",
    "Lag: now - next_run_at for oldest due schedule (seconds)",
)

due_schedules_queue_depth = Gauge(
    "smartlms_due_schedules_queue_depth",
    "Number of enabled schedules with next_run_at <= now (waiting)",
)

celery_workers_active = Gauge(
    "smartlms_celery_workers_active",
    "Active Celery workers",
    ["queue", "hostname"],
)

database_connections_active = Gauge(
    "smartlms_database_connections_active",
    "Active database connections",
)

ollama_model_loaded = Gauge(
    "smartlms_ollama_model_loaded",
    "Ollama model load status",
    ["model_name"],
)

# ═════════════════════════════════════════════════════════════════════════════
# Summary
# ═════════════════════════════════════════════════════════════════════════════

recorder_session_steps = Summary(
    "smartlms_recorder_session_steps",
    "Number of steps recorded per session",
)

builder_nodes_per_scenario = Summary(
    "smartlms_builder_nodes_per_scenario",
    "Number of nodes in builder scenarios",
)

# ═════════════════════════════════════════════════════════════════════════════
# Декораторы
# ═════════════════════════════════════════════════════════════════════════════


def track_scenario_run(slug: str, scenario_type: str) -> Callable:
    """Декоратор для async-функции запуска сценария — фиксирует duration и счётчик."""

    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            start = time.perf_counter()
            status = "success"
            try:
                return await func(*args, **kwargs)
            except Exception:
                status = "failure"
                raise
            finally:
                dur = time.perf_counter() - start
                scenario_runs_total.labels(
                    slug=slug, status=status, scenario_type=scenario_type
                ).inc()
                scenario_duration_seconds.labels(
                    slug=slug, scenario_type=scenario_type
                ).observe(dur)

        return wrapper

    return decorator


# ═════════════════════════════════════════════════════════════════════════════
# HealthMetrics: сбор актуального состояния системы
# ═════════════════════════════════════════════════════════════════════════════


class HealthMetrics:
    """Сборщики метрик здоровья — вызываются из эндпоинта /metrics перед экспортом."""

    @staticmethod
    def collect_celery_metrics() -> None:
        """Количество активных задач Celery по воркерам."""
        try:
            from app.celery_app import celery_app  # local import — нет циклов

            inspect = celery_app.control.inspect(timeout=1.0)
            active: dict[str, list] = inspect.active() or {}
            for hostname, tasks in active.items():
                # Имя очереди угадываем по prefix hostname (worker-default@host)
                queue = hostname.split("@")[0] if "@" in hostname else hostname
                celery_workers_active.labels(queue=queue, hostname=hostname).set(
                    len(tasks)
                )
        except Exception as exc:  # pragma: no cover
            logger.debug("collect_celery_metrics error: %s", exc)

    @staticmethod
    def collect_db_metrics() -> None:
        """Активные соединения к PostgreSQL (только PG, SQLite возвращает 0)."""
        try:
            from sqlalchemy import text  # noqa: PLC0415
            from app.db.session import engine  # noqa: PLC0415

            if "postgresql" not in str(engine.url):
                return
            with engine.connect() as conn:
                result = conn.execute(
                    text(
                        "SELECT count(*) FROM pg_stat_activity WHERE state = 'active'"
                    )
                )
                count = result.scalar() or 0
                database_connections_active.set(count)
        except Exception as exc:  # pragma: no cover
            logger.debug("collect_db_metrics error: %s", exc)

    @staticmethod
    def collect_orchestrator_queue_sla_metrics() -> None:
        """Текущее число «зависших» в queued и эффективный порог SLA (как в /api/orchestrator/health)."""
        try:
            from app.db.session import SessionLocal  # noqa: PLC0415
            from app.services.robin_orchestrator import (  # noqa: PLC0415
                count_orchestrator_queued_over_sla,
                resolve_orchestrator_queue_sla_seconds,
            )

            db = SessionLocal()
            try:
                sla_sec = resolve_orchestrator_queue_sla_seconds(db)
                orchestrator_queue_sla_threshold_seconds.set(float(sla_sec))
                over = count_orchestrator_queued_over_sla(db, sla_sec)
                orchestrator_queued_over_sla.set(float(over))
            finally:
                db.close()
        except Exception as exc:  # pragma: no cover
            logger.debug("collect_orchestrator_queue_sla_metrics error: %s", exc)

    @staticmethod
    def collect_redis_metrics() -> None:
        """Глубина очереди оркестратора и число активных browser-сессий из Redis."""
        try:
            # Единый источник с `ScenarioOrchestrator` (префикс slms:orch), не legacy-ключи orchestrator:*.
            from app.services.scenario_orchestrator import orchestrator  # noqa: PLC0415

            qd = orchestrator.get_queue_depth()
            orchestrator_queue_depth.labels(queue_name="slms_orch").set(qd.queued)
            # Раздельных ключей headless/headed в Redis нет — отражаем суммарный in-flight в headless.
            active_browser_sessions.labels(execution_mode="headless").set(qd.active)
            active_browser_sessions.labels(execution_mode="headed").set(0)
        except Exception as exc:  # pragma: no cover
            logger.debug("collect_redis_metrics error: %s", exc)


# ═════════════════════════════════════════════════════════════════════════════
# FastAPI router — GET /api/metrics
# ═════════════════════════════════════════════════════════════════════════════

from fastapi import APIRouter
from fastapi.responses import Response

metrics_router = APIRouter(tags=["monitoring"])


@metrics_router.get(
    "/metrics",
    summary="Prometheus metrics",
    response_class=Response,
    include_in_schema=False,
)
def get_metrics() -> Response:
    """
    Эндпоинт для Prometheus-скрейпера.
    Перед экспортом обновляет актуальные gauge-метрики.
    Доступен без аутентификации (protect at the nginx/network level).
    """
    HealthMetrics.collect_celery_metrics()
    HealthMetrics.collect_db_metrics()
    HealthMetrics.collect_orchestrator_queue_sla_metrics()
    HealthMetrics.collect_redis_metrics()
    data = generate_latest(REGISTRY)
    return Response(content=data, media_type=CONTENT_TYPE_LATEST)
