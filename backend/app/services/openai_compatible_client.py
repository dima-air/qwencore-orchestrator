"""
@file: openai_compatible_client.py
@description: Вызов OpenAI-совместимого Chat Completions API (v1/chat/completions).
              Подходит для OpenAI, Azure OpenAI (через base URL), vLLM, LM Studio, DeepSeek, Groq, Mistral.
@created: 2026-04-08
"""

from __future__ import annotations

import json
from typing import Any

import httpx


class OpenAICompatibleError(Exception):
    """Ошибка HTTP или формата ответа у OpenAI-совместимого эндпоинта."""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


def _chat_completions_url(base_url: str) -> str:
    b = base_url.strip().rstrip("/")
    if b.endswith("/v1"):
        return b + "/chat/completions"
    return b + "/v1/chat/completions"


def _extract_message_text(message: dict[str, Any]) -> str:
    """
    Достаёт текст ответа из message.
    Разные провайдеры: строка, массив блоков (multimodal), пустая строка + reasoning (reasoner).
    """
    raw = message.get("content")
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    if isinstance(raw, list):
        parts: list[str] = []
        for block in raw:
            if isinstance(block, dict):
                if block.get("type") == "text" and isinstance(block.get("text"), str):
                    parts.append(block["text"])
                elif isinstance(block.get("content"), str):
                    parts.append(block["content"])
            elif isinstance(block, str):
                parts.append(block)
        joined = "".join(parts).strip()
        if joined:
            return joined
    for k in ("reasoning_content", "reasoning"):
        alt = message.get(k)
        if isinstance(alt, str) and alt.strip():
            return alt.strip()
    return ""


def _format_error_body(status_code: int, text: str) -> str:
    snippet = (text or "")[:1200]
    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        return f"LLM API HTTP {status_code}: {snippet}"
    err = data.get("error")
    if isinstance(err, dict) and isinstance(err.get("message"), str):
        return f"LLM API HTTP {status_code}: {err['message']}"
    if isinstance(err, str):
        return f"LLM API HTTP {status_code}: {err}"
    return f"LLM API HTTP {status_code}: {snippet}"


def openai_compatible_chat(
    base_url: str,
    api_key: str,
    model: str,
    messages: list[dict[str, str]],
    *,
    timeout: float = 120.0,
    max_tokens: int | None = 8192,
) -> str:
    """
    POST .../v1/chat/completions с Bearer-токеном.
    messages: [{"role": "system"|"user"|"assistant", "content": "..."}]
    """
    if not api_key.strip():
        raise OpenAICompatibleError(
            "Не задан API-ключ для OpenAI-совместимого провайдера (задайте в Администрирование → Настройки)."
        )
    model_stripped = (model or "").strip()
    if not model_stripped:
        raise OpenAICompatibleError(
            "Не задано имя модели для LLM (задайте в Администрирование → Настройки для выбранного провайдера)."
        )

    url = _chat_completions_url(base_url)
    headers = {
        "Authorization": f"Bearer {api_key.strip()}",
        "Content-Type": "application/json",
    }
    payload: dict[str, Any] = {
        "model": model_stripped,
        "messages": messages,
    }
    if max_tokens is not None and max_tokens > 0:
        payload["max_tokens"] = max_tokens
    try:
        with httpx.Client(timeout=timeout) as client:
            r = client.post(url, json=payload, headers=headers)
    except httpx.RequestError as e:
        raise OpenAICompatibleError(f"Нет связи с LLM API ({url}): {e!s}") from e

    if r.status_code >= 400:
        raise OpenAICompatibleError(
            _format_error_body(r.status_code, r.text or ""),
            status_code=r.status_code,
        )

    try:
        data = r.json()
    except ValueError as e:
        raise OpenAICompatibleError(f"LLM API: невалидный JSON: {e!s}") from e

    choices = data.get("choices") or []
    if not choices:
        raise OpenAICompatibleError("LLM API: пустой choices[]")

    choice0 = choices[0]
    msg = choice0.get("message") or {}
    if not isinstance(msg, dict):
        raise OpenAICompatibleError("LLM API: неверный формат message")
    finish_reason = choice0.get("finish_reason")
    text = _extract_message_text(msg)
    if finish_reason == "length":
        raise OpenAICompatibleError(
            "Ответ модели обрезан лимитом вывода (max_tokens). "
            "Для импорта больших файлов уменьшите исходник, разбейте модуль или повторите анализ."
        )
    if not text:
        raise OpenAICompatibleError(
            "LLM API: пустой ответ модели (message.content). Проверьте модель и провайдер в настройках."
        )
    return text
