"""
@file: sensitive_params_redact.py
@description: Маскирование чувствительных полей в словарях параметров (оркестратор, API «повторить»).
@created: 2026-04-13
"""

from __future__ import annotations

from typing import Any

# Подстроки в имени ключа — значение не отдаём пользователю в сыром виде.
_SENSITIVE_KEY_MARKERS: tuple[str, ...] = (
    "password",
    "secret",
    "token",
    "cookie",
    "pipassword",
    "api_key",
    "authorization",
)


def _is_sensitive_key(key: str) -> bool:
    k = key.lower()
    return any(m in k for m in _SENSITIVE_KEY_MARKERS)


def redact_orchestrator_launch_params(params: dict[str, Any]) -> dict[str, Any]:
    """Рекурсивно заменяет значения по ключам с паролями/секретами на маску."""
    out: dict[str, Any] = {}
    for k, v in params.items():
        if isinstance(v, dict):
            out[k] = redact_orchestrator_launch_params(v)
        elif isinstance(v, list):
            out[k] = [
                redact_orchestrator_launch_params(x) if isinstance(x, dict) else x for x in v
            ]
        elif _is_sensitive_key(k) and v not in (None, ""):
            out[k] = "***"
        else:
            out[k] = v
    return out
