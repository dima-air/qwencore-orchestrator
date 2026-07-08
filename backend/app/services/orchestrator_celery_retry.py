"""
@file: orchestrator_celery_retry.py
@description: Общая логика повтора Celery при транзиентных ошибках (оркестратор / фоновые сценарии).
@created: 2026-04-13
"""

from __future__ import annotations

from typing import Any

from app.core.config import get_settings
from app.services.orchestrator_transient import is_transient_orchestrator_exception


def raise_orchestrator_retry_if_transient(task_self: Any, slug: str, exc: BaseException) -> None:
    """
    Если ошибка транзиентная и лимит повторов не исчерпан — бросает ``task_self.retry``.
    Иначе возвращает управление: вызывающий записывает ``err_text`` и пробрасывает исключение.
    """
    settings = get_settings()
    max_r = settings.orchestrator_retry_attempts
    delay_sec = settings.orchestrator_retry_delay_sec
    try:
        from app.services.scenario_execution_config import get_execution_config_by_slug_sessionless

        ex_loc = get_execution_config_by_slug_sessionless(slug)
        if ex_loc and isinstance(ex_loc.get("retry"), dict):
            rr = ex_loc["retry"]
            if isinstance(rr.get("max_attempts"), int) and rr["max_attempts"] >= 0:
                max_r = rr["max_attempts"]
            if isinstance(rr.get("delay_seconds"), int) and rr["delay_seconds"] >= 0:
                delay_sec = rr["delay_seconds"]
    except Exception:
        pass

    if not (max_r > 0 and task_self.request.retries < max_r and is_transient_orchestrator_exception(exc)):
        return

    n = task_self.request.retries + 1
    task_self.update_state(
        state="RETRY",
        meta={
            "pct": min(95, n * 25),
            "message": (
                f"Временная ошибка сети, повтор {n}/{max_r} "
                f"через {delay_sec} с…"
            ),
        },
    )
    raise task_self.retry(exc=exc, countdown=delay_sec)
