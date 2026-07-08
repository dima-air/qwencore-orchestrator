"""
@file: paths.py
@description: Корневые пути для модуля СЦО (данные относительно smartlms/).
@dependencies: pathlib
@created: 2026-03-25
"""

from __future__ import annotations

from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parents[2]
SMARTLMS_ROOT = _BACKEND_DIR.parent

# Совместимость с перенесённым кодом SCO
SCO_ROOT = SMARTLMS_ROOT
