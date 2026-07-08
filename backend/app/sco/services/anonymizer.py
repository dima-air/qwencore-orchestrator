"""
@file: anonymizer.py
@description: Деперсонализация данных перед отправкой в LLM
@dependencies: re
@created: 2025-03-17
"""

import re
from typing import Any


# Паттерны для маскировки ПДн
PATTERNS = [
    (r"\b[А-ЯЁ][а-яё]+\s+[А-ЯЁ][а-яё]+(?:\s+[А-ЯЁ][а-яё]+)?\b", "PERSON_NAME"),
    (r"\b[A-Za-z]+\s+[A-Za-z]+\b", "PERSON_NAME_LATIN"),
    (r"\b[\w.-]+@[\w.-]+\.\w+\b", "EMAIL"),
    (r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b", "IP_ADDRESS"),
    (r"\b\+7\s?\(?\d{3}\)?\s?\d{3}[-\s]?\d{2}[-\s]?\d{2}\b", "PHONE"),
]

TOKEN_PREFIX = "ANON_"


def anonymize(text: str) -> tuple[str, dict[str, str]]:
    """
    Маскирует ПДн в тексте. Возвращает (маскированный_текст, словарь токен->оригинал).
    """
    mapping = {}
    result = text

    for pattern, token_type in PATTERNS:
        for m in re.finditer(pattern, result):
            original = m.group(0)
            token = f"{TOKEN_PREFIX}{token_type}_{len(mapping)}"
            mapping[token] = original
            result = result.replace(original, token, 1)

    return result, mapping


def deanonymize(text: str, mapping: dict[str, str]) -> str:
    """Восстанавливает оригинальные значения из маскированного текста."""
    result = text
    for token, original in mapping.items():
        result = result.replace(token, original)
    return result
