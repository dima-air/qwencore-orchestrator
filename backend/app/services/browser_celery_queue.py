"""
@file: browser_celery_queue.py
@description: Имена очередей Celery для Playwright-сценариев и выбор очереди по режиму headless/headed.
@dependencies: os, app.core.config
@created: 2026-04-10
"""

from __future__ import annotations

import os

from app.core.config import Settings, get_settings

# Раздельные маршруты v0.5: масштабировать headless и headed независимо.
CELERY_QUEUE_BROWSER_HEADLESS = "browser_headless"
CELERY_QUEUE_BROWSER_HEADED = "browser_headed"
# Старые деплои / сообщения до обновления worker-browser.
CELERY_QUEUE_BROWSER_LEGACY = "browser_queue"


def resolve_headless_for_browser_task(settings: Settings | None = None) -> bool:
    """Согласовано с BrowserScenario._resolve_headless (execution_mode + SMARTLMS_HEADED_MODE)."""
    s = settings or get_settings()
    mode = s.browser_execution_mode
    if mode == "headless":
        return True
    if mode == "headed":
        return False
    return os.getenv("SMARTLMS_HEADED_MODE", "false").lower() != "true"


def resolve_browser_scenario_celery_queue(settings: Settings | None = None) -> str:
    """Очередь для постановки upload_courses_browser_task и аналогичных browser-задач."""
    return (
        CELERY_QUEUE_BROWSER_HEADLESS
        if resolve_headless_for_browser_task(settings)
        else CELERY_QUEUE_BROWSER_HEADED
    )
