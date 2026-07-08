"""
@file: llm_unified.py
@description: Единая точка вызова LLM для AI-помощников: Ollama или OpenAI Chat Completions–совместимые API.
              Рабочие значения — в app_settings (БД), дефолты — в реестре глобальных настроек (не из .env).
@created: 2026-04-08
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from sqlalchemy.orm import Session

from app.services.app_settings_service import get_int_setting_db, get_str_setting_db
from app.services.ollama_client import OllamaError, ollama_chat
from app.services.openai_compatible_client import OpenAICompatibleError, openai_compatible_chat

if TYPE_CHECKING:
    pass

logger = logging.getLogger(__name__)


class LLMChatError(Exception):
    """Обобщённая ошибка вызова LLM (для HTTP 503 в assistant API)."""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


_OPENAI_STYLE: frozenset[str] = frozenset(
    {"openai_compatible", "deepseek", "groq", "mistral"}
)

_PROVIDER_LABEL_RU: dict[str, str] = {
    "openai_compatible": "OpenAI-совместимый API",
    "deepseek": "DeepSeek",
    "groq": "Groq",
    "mistral": "Mistral AI",
}

_PROVIDER_DISPLAY_RU: dict[str, str] = {
    "ollama": "Ollama",
    "openai_compatible": "OpenAI-совместимый API",
    "deepseek": "DeepSeek",
    "groq": "Groq",
    "mistral": "Mistral AI",
}


def normalize_ai_llm_provider(raw: str | None) -> str:
    p = (raw or "ollama").strip().lower()
    if p not in ("ollama", "openai_compatible", "deepseek", "groq", "mistral"):
        return "ollama"
    return p


def _provider_from_db(db: Session | None) -> str:
    return normalize_ai_llm_provider(get_str_setting_db(db, "ai_llm_provider"))


def _openai_style_triplet(db: Session | None, provider: str) -> tuple[str, str, str]:
    """(base_url, api_key, model) для Chat Completions."""
    assert provider in _OPENAI_STYLE
    if provider == "openai_compatible":
        return (
            get_str_setting_db(db, "openai_compatible_base_url"),
            get_str_setting_db(db, "openai_compatible_api_key"),
            get_str_setting_db(db, "openai_compatible_model"),
        )
    if provider == "deepseek":
        return (
            get_str_setting_db(db, "deepseek_base_url"),
            get_str_setting_db(db, "deepseek_api_key"),
            get_str_setting_db(db, "deepseek_model"),
        )
    if provider == "groq":
        return (
            get_str_setting_db(db, "groq_base_url"),
            get_str_setting_db(db, "groq_api_key"),
            get_str_setting_db(db, "groq_model"),
        )
    if provider == "mistral":
        return (
            get_str_setting_db(db, "mistral_base_url"),
            get_str_setting_db(db, "mistral_api_key"),
            get_str_setting_db(db, "mistral_model"),
        )
    return ("", "", "")


def assistant_llm_status_fields(db: Session) -> dict[str, Any]:
    """Поля для AssistantStatusResponse: активный провайдер, URL, модель, наличие ключа."""
    p = _provider_from_db(db)
    display = _PROVIDER_DISPLAY_RU.get(p, p)
    if p == "ollama":
        return {
            "ai_llm_provider": p,
            "llm_provider_display": display,
            "llm_active_base_url": get_str_setting_db(db, "ollama_base_url"),
            "llm_active_model": get_str_setting_db(db, "ollama_model"),
            "llm_api_key_configured": True,
        }
    base, key, model = _openai_style_triplet(db, p)
    return {
        "ai_llm_provider": p,
        "llm_provider_display": display,
        "llm_active_base_url": base,
        "llm_active_model": model,
        "llm_api_key_configured": bool(key and str(key).strip()),
    }


def unified_llm_chat(
    messages: list[dict[str, str]],
    *,
    db: Session | None = None,
    timeout: float | None = None,
    model_override: str | None = None,
    max_output_tokens: int | None = None,
) -> str:
    """
    Вызывает активный провайдер LLM согласно ai_llm_provider.

    ``model_override`` — если задан непустой, подставляется вместо модели из настроек провайдера
    (для python_import.* и др.).
    ``max_output_tokens`` — лимит токенов ответа (Ollama ``num_predict`` / Chat Completions ``max_tokens``).
    Если не указан, используется 8192.
    """
    to = float(
        timeout if timeout is not None else max(30, min(900, get_int_setting_db(db, "ollama_timeout_seconds") or 120))
    )
    provider = _provider_from_db(db)
    ov = (model_override or "").strip() or None
    requested = max_output_tokens if max_output_tokens is not None else 8192
    ceiling = get_int_setting_db(db, "ai_llm_max_output_tokens")
    if ceiling < 1:
        ceiling = 8192
    ceiling = min(ceiling, 128_000)
    out_cap = min(requested, ceiling)

    if provider in _OPENAI_STYLE:
        base, key, model = _openai_style_triplet(db, provider)
        model = ov or model
        label = _PROVIDER_LABEL_RU.get(provider, provider)
        if not (base or "").strip():
            raise LLMChatError(
                f"Выбран провайдер «{label}», но не задан базовый URL в настройках."
            )
        try:
            return openai_compatible_chat(
                base.strip(),
                key,
                model,
                messages,
                timeout=to,
                max_tokens=out_cap,
            )
        except OpenAICompatibleError as e:
            raise LLMChatError(str(e), status_code=e.status_code) from e

    base = get_str_setting_db(db, "ollama_base_url")
    model = ov or get_str_setting_db(db, "ollama_model")
    try:
        return ollama_chat(base, model, messages, timeout=to, num_predict=out_cap)
    except OllamaError as e:
        raise LLMChatError(str(e), status_code=e.status_code) from e


def effective_llm_provider_label(db: Session | None) -> str:
    p = _provider_from_db(db)
    return _PROVIDER_DISPLAY_RU.get(p, p)
