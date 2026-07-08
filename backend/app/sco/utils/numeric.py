"""
@file: numeric.py
@description: Безопасное преобразование числовых значений (модуль СЦО).
@dependencies: typing
@created: 2026-03-25
"""

from __future__ import annotations

from typing import Any


def safe_float(v: Any) -> float | None:
    if v is None:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def safe_int(v: Any) -> int | None:
    if v is None:
        return None
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None
