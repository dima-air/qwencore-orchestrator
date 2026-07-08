"""
@file: browser_scenario.py
@description: Базовый класс для интерфейсных сценариев (Playwright); lazy-import внутри run.
@dependencies: playwright (optional extra [browser])
@created: 2026-03-28
"""

from __future__ import annotations

import os
from abc import ABC, abstractmethod
from typing import Any, Literal


class BrowserScenario(ABC):
    """Базовый класс для интерфейсных сценариев (Playwright); SM9-наряды — см. EsppWebOrderScenario.

    execution_mode:
      "headless" — без GUI (prod/Celery по умолчанию).
      "headed"   — с GUI (отладка); в Docker требует Xvfb (DISPLAY=:99).
      "auto"     — headless, если SMARTLMS_HEADED_MODE≠"true", иначе headed.
    """

    def __init__(
        self,
        *,
        execution_mode: Literal["headless", "headed", "auto"] = "auto",
        # headless: bool сохранён для обратной совместимости; игнорируется при явном execution_mode
        headless: bool | None = None,
        timeout_ms: int = 120_000,
    ) -> None:
        if headless is not None and execution_mode == "auto":
            # Старые вызовы типа BrowserScenario(headless=True)
            self.execution_mode: Literal["headless", "headed", "auto"] = (
                "headless" if headless else "headed"
            )
        else:
            self.execution_mode = execution_mode
        self.timeout_ms = timeout_ms

    def _resolve_headless(self) -> bool:
        """Вычисляет итоговый headless-флаг по execution_mode и переменной окружения."""
        if self.execution_mode == "headless":
            return True
        if self.execution_mode == "headed":
            return False
        # auto: смотрим на переменную окружения
        return os.getenv("SMARTLMS_HEADED_MODE", "false").lower() != "true"

    @abstractmethod
    async def execute(self, page: Any, celery_task: Any, **kwargs: Any) -> dict[str, Any]:
        raise NotImplementedError

    async def run(self, celery_task: Any, **kwargs: Any) -> dict[str, Any]:
        from playwright.async_api import async_playwright

        headless = self._resolve_headless()
        launch_args = ["--no-sandbox", "--disable-dev-shm-usage"] if headless else []

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=headless, args=launch_args)
            try:
                context = await browser.new_context(
                    ignore_https_errors=not kwargs.get("verify_tls", True)
                )
                page = await context.new_page()
                page.set_default_timeout(self.timeout_ms)
                page.set_default_navigation_timeout(self.timeout_ms)
                try:
                    return await self.execute(page, celery_task, **kwargs)
                except Exception:
                    try:
                        req = getattr(celery_task, "request", None) if celery_task is not None else None
                        tid = getattr(req, "id", None) or "sync"
                        await page.screenshot(path=f"/tmp/slms_browser_{tid}.png")
                    except Exception:
                        pass
                    raise
                finally:
                    await context.close()
            finally:
                await browser.close()
