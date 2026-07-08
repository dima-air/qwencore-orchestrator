"""
@file: browser_use_agent.py
@description: AI-управление браузером через browser-use + Ollama (LangChain).
              Требует optional-extra [browser-ai].
              При отсутствии библиотек BrowserUseAgent.is_available() → False.
@created: 2026-04-08
"""

from __future__ import annotations

import logging
import time
from typing import Any

logger = logging.getLogger(__name__)

# ── Опциональный импорт browser-use / langchain-ollama ───────────────────────
try:
    from browser_use import Agent as _BrowserAgent  # type: ignore[import-not-found]
    from langchain_ollama import ChatOllama  # type: ignore[import-not-found]

    _BROWSER_USE_OK = True
except ImportError:
    _BROWSER_USE_OK = False
    logger.info(
        "browser-use / langchain-ollama не установлены. "
        "Browser Agent недоступен. Установите extra [browser-ai]."
    )


# ═════════════════════════════════════════════════════════════════════════════
# BrowserUseAgent
# ═════════════════════════════════════════════════════════════════════════════


class BrowserUseAgent:
    """
    Обёртка над browser-use + ChatOllama.

    Архитектура:
      - ChatOllama (LangChain) подключается к локальному Ollama.
      - browser_use.Agent выполняет задачу, управляя Playwright-браузером.
      - Весь процесс — self-hosted, без облачных API.

    Использование:
        agent = BrowserUseAgent()
        if agent.is_available():
            result = await agent.execute_task("открой главную страницу mirapolis и скопируй заголовок")
    """

    def is_available(self) -> bool:
        """
        True если:
        - библиотеки browser-use и langchain-ollama установлены,
        - Ollama доступен (простая проверка по URL из Settings).
        """
        if not _BROWSER_USE_OK:
            return False
        try:
            import httpx  # noqa: PLC0415

            from app.db.session import SessionLocal  # noqa: PLC0415
            from app.services.app_settings_service import get_str_setting_db  # noqa: PLC0415

            with SessionLocal() as db:
                base = get_str_setting_db(db, "ollama_base_url").strip().rstrip("/")
            if not base:
                return False
            resp = httpx.get(f"{base}/api/tags", timeout=3.0)
            return resp.status_code == 200
        except Exception:
            return False

    def get_unavailable_reason(self) -> str | None:
        """Человекочитаемая причина недоступности; None — если доступен."""
        if not _BROWSER_USE_OK:
            return (
                "browser-use / langchain-ollama не установлены. "
                "Установите: pip install 'smartlms[browser-ai]'"
            )
        try:
            import httpx  # noqa: PLC0415

            from app.db.session import SessionLocal  # noqa: PLC0415
            from app.services.app_settings_service import get_str_setting_db  # noqa: PLC0415

            with SessionLocal() as db:
                base = get_str_setting_db(db, "ollama_base_url").strip().rstrip("/")
            if not base:
                return "Не задан Ollama — базовый URL в настройках (ollama_base_url)."
            resp = httpx.get(f"{base}/api/tags", timeout=3.0)
            if resp.status_code != 200:
                return f"Ollama вернул HTTP {resp.status_code}"
        except Exception as exc:
            return f"Ollama недоступен: {exc}"
        return None

    async def execute_task(
        self,
        task_description: str,
        target_url: str | None = None,
        model: str | None = None,
        max_steps: int = 25,
    ) -> dict[str, Any]:
        """
        Выполняет произвольную задачу в браузере на естественном языке.

        Args:
            task_description: Что нужно сделать ("найди и скопируй...").
            target_url: Стартовый URL; None — агент определяет сам.
            model: Модель Ollama (умолчание из Settings).
            max_steps: Максимум шагов.

        Returns:
            dict: success, result, steps_taken, final_url, error, execution_time_seconds
        """
        from app.db.session import SessionLocal  # noqa: PLC0415
        from app.services.app_settings_service import (  # noqa: PLC0415
            get_int_setting_db,
            get_str_setting_db,
        )

        with SessionLocal() as db:
            ollama_base = get_str_setting_db(db, "ollama_base_url").strip() or "http://localhost:11434"
            default_model = get_str_setting_db(db, "ollama_model").strip() or "llama3"
            timeout_sec = max(30, min(900, get_int_setting_db(db, "ollama_timeout_seconds") or 120))
        model_name = model or default_model
        start_time = time.perf_counter()

        try:
            llm = ChatOllama(
                model=model_name,
                base_url=ollama_base,
                temperature=0.0,
                timeout=timeout_sec,
            )

            task = task_description
            if target_url:
                task = f"Начни с URL: {target_url}\n\n{task_description}"

            agent = _BrowserAgent(
                task=task,
                llm=llm,
                max_steps=max_steps,
            )

            history = await agent.run()

            # Извлекаем финальный результат из истории
            final_result: str | None = None
            steps_taken = len(history.history) if hasattr(history, "history") else 0
            final_url: str | None = None

            if hasattr(history, "final_result"):
                final_result = str(history.final_result()) if callable(history.final_result) else str(history.final_result)
            elif hasattr(history, "history") and history.history:
                last = history.history[-1]
                if hasattr(last, "result"):
                    final_result = str(last.result)

            elapsed = time.perf_counter() - start_time
            return {
                "success": True,
                "result": final_result,
                "steps_taken": steps_taken,
                "final_url": final_url,
                "error": None,
                "execution_time_seconds": round(elapsed, 2),
            }

        except Exception as exc:
            elapsed = time.perf_counter() - start_time
            logger.exception("BrowserUseAgent.execute_task failed")
            return {
                "success": False,
                "result": None,
                "steps_taken": 0,
                "final_url": None,
                "error": str(exc)[:1000],
                "execution_time_seconds": round(elapsed, 2),
            }

    async def assist_failing_scenario(
        self,
        scenario_code: str,
        error_message: str,
        model: str | None = None,
    ) -> dict[str, Any]:
        """
        AI-анализ упавшего сценария: предлагает исправления через Ollama.
        Не запускает браузер — только LLM-анализ.
        """
        from app.db.session import SessionLocal  # noqa: PLC0415
        from app.services.llm_unified import LLMChatError, unified_llm_chat  # noqa: PLC0415

        prompt = (
            f"Сценарий Playwright упал с ошибкой:\n\n"
            f"```\n{error_message[:2000]}\n```\n\n"
            f"Код сценария (фрагмент):\n\n"
            f"```python\n{scenario_code[:3000]}\n```\n\n"
            "Предложи исправления. Укажи конкретные строки, если возможно."
        )
        messages = [
            {"role": "system", "content": "Ты — эксперт по Playwright и Python-автоматизации. Отвечай по-русски."},
            {"role": "user", "content": prompt},
        ]
        try:
            with SessionLocal() as db:
                reply = unified_llm_chat(messages, db=db)
            return {"success": True, "suggestion": reply}
        except LLMChatError as exc:
            return {"success": False, "suggestion": None, "error": str(exc)}

    async def extract_data_from_page(
        self,
        page_url: str,
        data_description: str,
        model: str | None = None,
    ) -> dict[str, Any]:
        """
        Открывает URL и извлекает данные по описанию.
        Сокращённый вызов execute_task с готовой формулировкой.
        """
        task = f"Перейди на {page_url}. Найди и извлеки: {data_description}. Верни данные в структурированном виде."
        return await self.execute_task(
            task_description=task,
            target_url=page_url,
            model=model,
        )


# Синглтон — используется в API-роутере
browser_use_agent = BrowserUseAgent()
