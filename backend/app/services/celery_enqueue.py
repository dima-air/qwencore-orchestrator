"""
@file: celery_enqueue.py
@description: Постановка Celery-задач сценариев в фоновом потоке — HTTP ответ не ждёт выполнения при celery_task_always_eager.
@dependencies: celery, scenario_audit, SessionLocal
@created: 2026-03-27
"""

from __future__ import annotations

import logging
import threading
import time
import uuid
from typing import Any

from celery import Task

from app.db.session import SessionLocal
from app.models.scenario_run import ScenarioRun
from app.services.scenario_audit import attach_celery_task_id, mark_celery_enqueue_failed

logger = logging.getLogger(__name__)


def orchestrator_priority_to_celery(priority: int) -> int:
    """Приоритет API оркестратора (1–10) → Celery Redis transport (0–9, выше — раньше)."""
    p = int(priority)
    return max(0, min(9, max(1, min(10, p)) - 1))


def _orchestrator_canvas_signatures(
    links: list[tuple[Task, dict[str, Any]]],
) -> list[Any]:
    """Превращает пары (task, async_kw) в список Celery Signature (``si`` + ``set``)."""
    sigs: list[Any] = []
    for task, async_kw in links:
        args = async_kw.get("args") or []
        opts = {k: v for k, v in async_kw.items() if k != "args"}
        sigs.append(task.si(*args).set(**opts))
    return sigs


def prepare_enqueue_celery_scenario_task(
    task: Task,
    args: tuple[Any, ...],
    *,
    db: Any,
    run: ScenarioRun,
    queue: str | None = None,
    celery_priority: int | None = None,
    apply_async_extra: dict[str, Any] | None = None,
) -> tuple[str, dict[str, Any]]:
    """Генерирует ``task_id``, ``attach_celery_task_id``, kwargs для ``apply_async`` (без вызова)."""
    task_id = str(uuid.uuid4())
    attach_celery_task_id(db, run, task_id)
    async_kw: dict[str, Any] = {"args": list(args), "task_id": task_id}
    if queue:
        async_kw["queue"] = queue
    if celery_priority is not None:
        async_kw["priority"] = orchestrator_priority_to_celery(celery_priority)
    if apply_async_extra:
        for k, v in apply_async_extra.items():
            if v is not None:
                async_kw[k] = v
    return task_id, async_kw


def apply_orchestrator_celery_chain(
    links: list[tuple[Task, dict[str, Any]]],
) -> None:
    """Последовательный Celery ``chain`` из разных задач (``run_scenario_task``, ``upload_courses_browser_task``, …)."""
    from celery import chain

    sigs = _orchestrator_canvas_signatures(links)
    chain(*sigs).apply_async()


def apply_orchestrator_celery_group(
    links: list[tuple[Task, dict[str, Any]]],
) -> None:
    """
    Параллельный Celery ``group``: независимые подписи (Canvas-precursor для parallel batch / fan-out).
    Пустой список — no-op.
    """
    from celery import group

    if not links:
        return
    group(_orchestrator_canvas_signatures(links)).apply_async()


def apply_orchestrator_celery_chord(
    header_links: list[tuple[Task, dict[str, Any]]],
    callback_task: Task,
    callback_async_kw: dict[str, Any],
) -> None:
    """
    Celery ``chord``: параллельный ``group`` (header), затем задача-callback с результатами списка.
    Пустой header — ``ValueError``. Формат ``callback_async_kw`` — как у других хелперов (``args``, ``task_id``, …).
    """
    from celery import chord, group

    if not header_links:
        raise ValueError("chord header must not be empty")
    header_sigs = _orchestrator_canvas_signatures(header_links)
    cb_args = callback_async_kw.get("args") or []
    cb_opts = {k: v for k, v in callback_async_kw.items() if k != "args"}
    body = callback_task.si(*cb_args).set(**cb_opts)
    chord(group(header_sigs), body).apply_async()


def enqueue_celery_scenario_task(
    task: Task,
    args: tuple[Any, ...],
    *,
    db: Any,
    run: ScenarioRun,
    queue: str | None = None,
    celery_priority: int | None = None,
    apply_async_extra: dict[str, Any] | None = None,
) -> str:
    """
    Сразу фиксирует celery_task_id и возвращает его клиенту; apply_async вызывается в daemon-thread.
    При eager-режиме длинная задача не блокирует ответ POST .../start.
    """
    task_id, async_kw = prepare_enqueue_celery_scenario_task(
        task,
        args,
        db=db,
        run=run,
        queue=queue,
        celery_priority=celery_priority,
        apply_async_extra=apply_async_extra,
    )
    run_id = run.id

    def runner() -> None:
        try:
            time.sleep(0.25)
            task.apply_async(**async_kw)
        except Exception as e:
            logger.exception("Celery apply_async failed task_id=%s", task_id)
            db2 = SessionLocal()
            try:
                r2 = db2.query(ScenarioRun).filter(ScenarioRun.id == run_id).first()
                if r2 is not None and r2.finished_at is None:
                    mark_celery_enqueue_failed(db2, r2, str(e))
            finally:
                db2.close()

    threading.Thread(target=runner, daemon=True).start()
    return task_id
