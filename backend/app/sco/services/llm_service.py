"""
@file: llm_service.py
@description: LLM для модуля СЦО (OpenAI-совместимый API, провайдеры в sco_llm_providers).
@dependencies: httpx, sqlalchemy, app.services.encryption, app.sco.models
@created: 2026-03-25
"""

from __future__ import annotations

import logging

import httpx
from sqlalchemy import select

from app.core.config import get_settings
from app.services.encryption import decrypt_secret
from app.sco.models import ScoLlmProvider, ScoPromptTemplate
from app.sco.services.anonymizer import anonymize, deanonymize
from app.sco.services.data_engine import load_data_from_doc
from app.sco.services.db_repository import get_data_for_llm_context, get_session

logger = logging.getLogger(__name__)

_FALLBACK_SYSTEM_PROMPT = (
    "Ты — аналитический помощник руководителя СЦО "
    "(Служба сервисно-цифрового обслуживания).\n"
    "Ты анализируешь данные о качестве и количестве обращений, "
    "времени решения, уровне автоматизации.\n"
    "Дай краткий, структурированный ответ на русском языке. "
    "Используй данные из контекста.\n"
    "Форматируй ответ в Markdown: **жирный** для выделения, "
    "списки через * или -, заголовки через ##."
)


def _provider_api_key(p: ScoLlmProvider) -> str:
    if not p.api_key_enc:
        return ""
    try:
        return decrypt_secret(p.api_key_enc)
    except ValueError:
        return ""


def _get_active_provider() -> dict | None:
    try:
        with get_session() as session:
            prov = session.execute(
                select(ScoLlmProvider).where(ScoLlmProvider.is_active == 1)
            ).scalar_one_or_none()
            if prov:
                return {
                    "api_base": prov.api_base,
                    "api_key": _provider_api_key(prov),
                    "model_name": prov.model_name,
                    "temperature": prov.temperature,
                    "max_tokens": prov.max_tokens,
                }
    except Exception as e:
        logger.warning("Не удалось загрузить провайдера СЦО из БД: %s", e)

    cfg = get_settings()
    if cfg.sco_llm_api_key.strip():
        return {
            "api_base": cfg.sco_llm_api_base.strip() or "https://api.deepseek.com",
            "api_key": cfg.sco_llm_api_key.strip(),
            "model_name": cfg.sco_llm_model.strip() or "deepseek-chat",
            "temperature": 0.3,
            "max_tokens": None,
        }
    return None


def _get_prompt(slug: str, fallback: str = "") -> str:
    try:
        with get_session() as session:
            p = session.execute(
                select(ScoPromptTemplate).where(ScoPromptTemplate.slug == slug)
            ).scalar_one_or_none()
            if p:
                return p.content
    except Exception as e:
        logger.warning("Не удалось загрузить промпт СЦО '%s': %s", slug, e)
    return fallback


def _get_default_prompt_for_category(category: str, fallback: str = "") -> str:
    try:
        with get_session() as session:
            p = session.execute(
                select(ScoPromptTemplate).where(
                    ScoPromptTemplate.category == category,
                    ScoPromptTemplate.is_default == 1,
                )
            ).scalar_one_or_none()
            if p:
                return p.content
    except Exception as e:
        logger.warning("Не удалось загрузить дефолтный промпт СЦО '%s': %s", category, e)
    return fallback


def _chat_completions_url(api_base: str) -> str:
    b = api_base.rstrip("/")
    if b.endswith("/v1"):
        return f"{b}/chat/completions"
    return f"{b}/v1/chat/completions"


def _build_context(week_id: int | None = None, period: str | None = None) -> str:
    data = None
    try:
        with get_session() as session:
            data = get_data_for_llm_context(session, week_id=week_id, period=period)
    except Exception as e:
        logger.warning("Failed to load LLM context from DB: %s", e)
    if not data or not data.get("quality", {}).get("groups") and not data.get("weekly", {}).get(
        "weekly"
    ):
        data = load_data_from_doc()

    parts: list[str] = []
    quality = data.get("quality", {})
    if quality.get("groups"):
        parts.append("Качественные показатели по рабочим группам:")
        for g in quality["groups"][:15]:
            parts.append(
                f"  - {g.get('group')}: качество {g.get('quality_fact')}, "
                f"своевременность {g.get('timeliness_fact')}, "
                f"оперативность {g.get('operativity_fact')}, "
                f"самостоятельность {g.get('independence_fact')}, "
                f"время решения {g.get('resolution_time_fact')}"
            )

    weekly = data.get("weekly", {}).get("weekly", {})
    if isinstance(weekly, dict) and weekly:
        parts.append("Количественные показатели за неделю:")
        for k, v in list(weekly.items())[:12]:
            parts.append(f"  - {k}: {v}")

    return "\n".join(parts) if parts else "Данные не загружены."


async def chat_with_llm(
    message: str,
    week_id: int | None = None,
    period: str | None = None,
) -> str:
    provider = _get_active_provider()
    if not provider:
        return "LLM-провайдер не настроен. Админ: настройки СЦО → LLM или SCO_LLM_* в .env."
    if not provider.get("api_key"):
        return "API ключ не задан. Добавьте ключ провайдера в БД или SCO_LLM_API_KEY."

    masked, mapping = anonymize(message)
    context = _build_context(week_id=week_id, period=period)
    system_prompt = _get_prompt("system", _FALLBACK_SYSTEM_PROMPT)
    payload: dict = {
        "model": provider["model_name"],
        "messages": [
            {"role": "system", "content": f"{system_prompt}\n\nКонтекст данных:\n{context}"},
            {"role": "user", "content": masked},
        ],
        "temperature": float(provider.get("temperature") or 0.3),
    }
    if provider.get("max_tokens"):
        payload["max_tokens"] = provider["max_tokens"]
    url = _chat_completions_url(provider["api_base"])
    headers: dict[str, str] = {"Content-Type": "application/json"}
    if provider["api_key"]:
        headers["Authorization"] = f"Bearer {provider['api_key']}"
    async with httpx.AsyncClient(timeout=120.0) as client:
        resp = await client.post(url, json=payload, headers=headers)
        resp.raise_for_status()
        data = resp.json()
    content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
    return deanonymize(str(content), mapping)


def _get_summary_slug_for_period(period: str | None) -> str:
    if not period:
        return "summary_week"
    if period.startswith("month:"):
        return "summary_month"
    if period.startswith("quarter:"):
        return "summary_quarter"
    return "summary_week"


async def generate_weekly_summary(period: str | None = None) -> str:
    context = _build_context(period=period)
    if "Данные не загружены" in context:
        return "Загрузите данные (Excel или синхронизация) для генерации сводки."
    slug = _get_summary_slug_for_period(period)
    fallback_summary = (
        "На основе данных сформируй краткую сводку для руководителя СЦО.\n"
        "Структура: ## Сводка\n\n**1. Ключевые достижения:**\n**2. Проблемные зоны:**\n**3. Рекомендации:**\n"
        "Контекст:\n{context}"
    )
    summary_prompt = _get_prompt(slug, "")
    if not summary_prompt:
        summary_prompt = _get_default_prompt_for_category("summary", fallback_summary)
    prompt = summary_prompt.replace("{context}", context)
    return await chat_with_llm(prompt, period=period)
