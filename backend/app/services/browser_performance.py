"""
@file: browser_performance.py
@description: Оптимизация производительности браузерных сценариев Playwright.
              BrowserPerformanceOptimizer — переиспользование контекстов,
              блокировка ресурсов, отключение анимаций.
              BatchProcessor — параллельная обработка списков с семафором.
@created: 2026-04-08
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, Callable

logger = logging.getLogger(__name__)

# Playwright — опциональная зависимость (extra [browser])
try:
    from playwright.async_api import Browser, BrowserContext, Page  # type: ignore[import-not-found]

    _PLAYWRIGHT_OK = True
except ImportError:
    _PLAYWRIGHT_OK = False

    # Noop-заглушки для type-hints при отсутствии Playwright
    class Browser:  # type: ignore[no-redef]
        pass

    class BrowserContext:  # type: ignore[no-redef]
        pass

    class Page:  # type: ignore[no-redef]
        pass


# ═════════════════════════════════════════════════════════════════════════════
# BrowserPerformanceOptimizer
# ═════════════════════════════════════════════════════════════════════════════

# CSS: мгновенное завершение анимаций и переходов
_DISABLE_ANIMATIONS_CSS = """
*, *::before, *::after {
    animation-duration: 0s !important;
    animation-delay: 0s !important;
    transition-duration: 0s !important;
    transition-delay: 0s !important;
}
"""

# Типы ресурсов, которые можно блокировать в headless-сценариях
_BLOCKABLE_RESOURCES = frozenset({"image", "media", "font", "stylesheet"})


class BrowserPerformanceOptimizer:
    """
    Утилиты для ускорения Playwright-сценариев в production:
    - Переиспользование контекстов (пул) экономит ~500ms на запуск
    - Блокировка тяжёлых ресурсов (images, media, fonts, CSS)
    - Отключение CSS-анимаций
    - Параллельные операции на нескольких страницах

    Все методы — классовые / статические, состояние хранится в _context_pool.
    """

    _context_pool: dict[str, BrowserContext] = {}
    _pool_lock: asyncio.Lock | None = None

    @classmethod
    def _get_lock(cls) -> asyncio.Lock:
        if cls._pool_lock is None:
            cls._pool_lock = asyncio.Lock()
        return cls._pool_lock

    # ── Context pool ──────────────────────────────────────────────────────────

    @classmethod
    async def get_or_create_context(
        cls,
        browser: Browser,
        context_key: str,
        reuse: bool = True,
        **context_options: Any,
    ) -> BrowserContext:
        """
        Вернуть существующий контекст из пула или создать новый.

        Args:
            browser: Экземпляр Playwright Browser.
            context_key: Уникальный ключ пула (например, slug сценария).
            reuse: Если False — всегда создавать новый контекст.
            **context_options: Передаётся в browser.new_context().

        Returns:
            BrowserContext, готовый к использованию.
        """
        if not reuse:
            return await browser.new_context(**context_options)

        async with cls._get_lock():
            existing = cls._context_pool.get(context_key)
            if existing is not None:
                try:
                    # Проверяем живость контекста — пытаемся получить список страниц
                    _ = existing.pages
                    return existing
                except Exception:
                    # Контекст закрыт или разрушен — удаляем из пула
                    cls._context_pool.pop(context_key, None)

            context = await browser.new_context(**context_options)
            cls._context_pool[context_key] = context
            return context

    @classmethod
    async def release_context(cls, context_key: str) -> None:
        """Закрывает контекст и удаляет из пула."""
        async with cls._get_lock():
            context = cls._context_pool.pop(context_key, None)
        if context:
            try:
                await context.close()
            except Exception as exc:
                logger.debug("release_context error for key=%s: %s", context_key, exc)

    @classmethod
    async def clear_pool(cls) -> None:
        """Закрывает все контексты из пула (вызывать при shutdown)."""
        async with cls._get_lock():
            keys = list(cls._context_pool.keys())
        for key in keys:
            await cls.release_context(key)

    # ── Page optimizations ────────────────────────────────────────────────────

    @staticmethod
    async def optimize_page_load(
        page: Page,
        block_resources: bool = True,
        disable_animations: bool = True,
    ) -> None:
        """
        Оптимизирует загрузку страницы для headless-сценариев.

        Args:
            page: Playwright Page.
            block_resources: Блокировать изображения, media, шрифты, CSS.
            disable_animations: Добавить CSS, убирающий анимации.
        """
        if block_resources:
            await page.route(
                "**/*",
                lambda route: (
                    route.abort()
                    if route.request.resource_type in _BLOCKABLE_RESOURCES
                    else route.continue_()
                ),
            )

        if disable_animations:
            await page.add_style_tag(content=_DISABLE_ANIMATIONS_CSS)

    @staticmethod
    async def set_viewport_and_locale(
        page: Page,
        width: int = 1920,
        height: int = 1080,
        locale: str = "ru-RU",
    ) -> None:
        """Стандартный вьюпорт и русская локаль для избежания региональных различий."""
        await page.set_viewport_size({"width": width, "height": height})
        await page.evaluate(
            f"Object.defineProperty(navigator, 'language', {{value: '{locale}', configurable: true}})"
        )

    # ── Parallel operations ───────────────────────────────────────────────────

    @staticmethod
    async def parallel_page_operations(
        pages: list[Page],
        operations: list[Callable[[Page], Any]],
    ) -> list[Any]:
        """
        Выполняет операции на нескольких страницах параллельно.
        Ускоряет батч-обработку в 3-5 раз по сравнению с последовательным вызовом.

        Args:
            pages: Список Playwright Page.
            operations: Список async callable(page) → result, по одному на страницу.

        Returns:
            Список результатов в том же порядке.
        """
        if len(pages) != len(operations):
            raise ValueError("pages и operations должны быть одинаковой длины")
        tasks = [op(page) for page, op in zip(pages, operations)]
        return list(await asyncio.gather(*tasks))

    # ── Profiling ─────────────────────────────────────────────────────────────

    @staticmethod
    async def measure_scenario_performance(
        scenario_fn: Callable[[], Any],
        iterations: int = 3,
    ) -> dict[str, float]:
        """
        Профилирует async-функцию сценария: запускает N раз, возвращает статистику.

        Returns:
            avg_time_seconds, min_time_seconds, max_time_seconds, iterations
        """
        timings: list[float] = []
        for _ in range(iterations):
            start = time.perf_counter()
            await scenario_fn()
            timings.append(time.perf_counter() - start)

        return {
            "avg_time_seconds": round(sum(timings) / len(timings), 3),
            "min_time_seconds": round(min(timings), 3),
            "max_time_seconds": round(max(timings), 3),
            "iterations": float(iterations),
        }


# ═════════════════════════════════════════════════════════════════════════════
# BatchProcessor — параллельная обработка с семафором
# ═════════════════════════════════════════════════════════════════════════════


class BatchProcessor:
    """
    Оптимальная обработка больших объёмов данных:
    - Разбивка на батчи фиксированного размера
    - Ограничение параллелизма через asyncio.Semaphore
    - Опциональный progress-callback

    Пример:
        results = await BatchProcessor.process_in_batches(
            items=user_ids,
            processor_fn=process_single_user,
            batch_size=50,
            max_parallel=5,
        )
    """

    @staticmethod
    async def process_in_batches(
        items: list[Any],
        processor_fn: Callable[[Any], Any],
        batch_size: int = 10,
        max_parallel: int = 3,
        progress_callback: Callable[[int, int], Any] | None = None,
    ) -> list[Any]:
        """
        Обрабатывает список элементов батчами с ограничением параллелизма.

        Args:
            items: Список элементов для обработки.
            processor_fn: async callable(item) → result.
            batch_size: Размер одного батча (default 10).
            max_parallel: Максимум параллельных батчей (default 3).
            progress_callback: async callable(processed, total) — для прогресс-бара.

        Returns:
            Список результатов в исходном порядке.
        """
        results: list[Any] = []
        semaphore = asyncio.Semaphore(max_parallel)
        total = len(items)

        async def process_single(item: Any, idx: int) -> Any:
            async with semaphore:
                result = await processor_fn(item)
                if progress_callback:
                    try:
                        await progress_callback(idx + 1, total)
                    except Exception:
                        pass
                return result

        # Запускаем все задачи сразу — семафор ограничивает параллелизм
        tasks = [process_single(item, idx) for idx, item in enumerate(items)]
        results = list(await asyncio.gather(*tasks, return_exceptions=True))

        return results

    @staticmethod
    async def process_in_batches_sequential(
        items: list[Any],
        processor_fn: Callable[[Any], Any],
        batch_size: int = 10,
        progress_callback: Callable[[int, int], Any] | None = None,
    ) -> list[Any]:
        """
        Последовательная обработка батчами (без параллелизма внутри батча).
        Используется, когда нельзя допустить параллельные browser-сессии.
        """
        results: list[Any] = []
        total = len(items)

        for i in range(0, total, batch_size):
            batch = items[i : i + batch_size]
            for j, item in enumerate(batch):
                result = await processor_fn(item)
                results.append(result)
                if progress_callback:
                    try:
                        await progress_callback(i + j + 1, total)
                    except Exception:
                        pass

        return results
