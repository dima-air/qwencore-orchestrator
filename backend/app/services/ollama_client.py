"""
@file: ollama_client.py
@description: Синхронный вызов Ollama /api/chat (локальный LLM, интранет).
@created: 2026-03-23
"""

from __future__ import annotations

from typing import Any

import httpx


class OllamaError(Exception):
    """Ollama недоступна или вернула ошибку."""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


def ollama_chat(
    base_url: str,
    model: str,
    messages: list[dict[str, str]],
    *,
    timeout: float = 120.0,
    num_predict: int | None = None,
) -> str:
    """
    POST {base}/api/chat с stream=false.
    messages: [{"role": "system"|"user"|"assistant", "content": "..."}]
    ``num_predict`` — лимит токенов ответа (Ollama options.num_predict).
    """
    url = base_url.rstrip("/") + "/api/chat"
    payload: dict[str, Any] = {"model": model, "messages": messages, "stream": False}
    if num_predict is not None and num_predict > 0:
        payload["options"] = {"num_predict": num_predict}
    try:
        with httpx.Client(timeout=timeout) as client:
            r = client.post(url, json=payload)
    except httpx.RequestError as e:
        raise OllamaError(f"Нет связи с Ollama ({url}): {e!s}") from e

    if r.status_code >= 400:
        snippet = r.text[:500] if r.text else ""
        raise OllamaError(
            f"Ollama HTTP {r.status_code}: {snippet}",
            status_code=r.status_code,
        )

    try:
        data = r.json()
    except ValueError as e:
        raise OllamaError(f"Ollama: невалидный JSON: {e!s}") from e

    msg = data.get("message") or {}
    content = msg.get("content")
    if not isinstance(content, str) or not content.strip():
        raise OllamaError("Ollama: пустой ответ (message.content)")
    return content.strip()
