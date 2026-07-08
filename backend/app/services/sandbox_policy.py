"""
@file: sandbox_policy.py
@description: Опциональная политика песочницы AST (JSON в репозитории или путь из env) —
              дополнительные allow/block для импортов и вызовов динамических сценариев.
@dependencies: app.core.config
@created: 2026-04-13
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_NAME = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")
_MAX_EXTRA = 200
_MAX_LEN = 64

_cache_path_mtime: tuple[str, float | None] | None = None
_merged: tuple[frozenset[str], frozenset[str], frozenset[str], frozenset[str]] | None = None


def _sanitize_ident_list(raw: Any, *, label: str) -> frozenset[str]:
    if raw is None:
        return frozenset()
    if not isinstance(raw, list):
        logger.warning("sandbox_policy: поле %s не список — пропущено", label)
        return frozenset()
    out: list[str] = []
    for i, item in enumerate(raw[:_MAX_EXTRA]):
        if not isinstance(item, str):
            continue
        s = item.strip()
        if len(s) > _MAX_LEN or not _NAME.match(s):
            logger.debug("sandbox_policy: %s[%s] пропущено: %r", label, i, item)
            continue
        out.append(s)
    return frozenset(out)


def _default_policy_path() -> Path:
    """Файл по умолчанию рядом с модулем (попадает в wheel вместе с пакетом)."""
    return Path(__file__).resolve().parent / "sandbox_policy.default.json"


def _resolve_policy_path() -> Path:
    from app.core.config import get_settings

    raw = (get_settings().sandbox_policy_path or "").strip()
    if raw:
        return Path(raw).expanduser().resolve()
    return _default_policy_path()


def _load_policy_dict(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        text = path.read_text(encoding="utf-8")
        data = json.loads(text)
    except Exception as exc:
        logger.warning("sandbox_policy: не удалось прочитать %s: %s", path, exc)
        return {}
    if not isinstance(data, dict):
        logger.warning("sandbox_policy: корень JSON не объект — %s", path)
        return {}
    return data


def clear_sandbox_policy_cache() -> None:
    """Сброс кэша (тесты или смена файла политики без смены mtime в edge-case)."""
    global _cache_path_mtime, _merged
    _cache_path_mtime = None
    _merged = None


def get_merged_sandbox_sets() -> tuple[frozenset[str], frozenset[str], frozenset[str], frozenset[str]]:
    """
    Возвращает эффективные множества: blocked_imports, allowed_imports, blocked_calls, blocked_attrs.
    Базовые константы из scenario_sandbox дополняются JSON; **заблокированное всегда сильнее allow**.
    """
    global _cache_path_mtime, _merged

    from app.services.scenario_sandbox import (
        _ALLOWED_IMPORTS,
        _BLOCKED_ATTRS,
        _BLOCKED_CALLS,
        _BLOCKED_IMPORTS,
    )

    path = _resolve_policy_path()
    mtime = path.stat().st_mtime if path.is_file() else None
    key = (str(path), mtime)
    if _merged is not None and _cache_path_mtime == key:
        return _merged

    data = _load_policy_dict(path)
    extra_a = _sanitize_ident_list(data.get("extra_allowed_imports"), label="extra_allowed_imports")
    extra_bi = _sanitize_ident_list(data.get("extra_blocked_imports"), label="extra_blocked_imports")
    extra_bc = _sanitize_ident_list(data.get("extra_blocked_calls"), label="extra_blocked_calls")
    extra_ba = _sanitize_ident_list(data.get("extra_blocked_attrs"), label="extra_blocked_attrs")

    blocked_imports = _BLOCKED_IMPORTS | extra_bi
    allowed_imports = _ALLOWED_IMPORTS | extra_a
    blocked_calls = _BLOCKED_CALLS | extra_bc
    blocked_attrs = _BLOCKED_ATTRS | extra_ba

    _cache_path_mtime = key
    _merged = (blocked_imports, allowed_imports, blocked_calls, blocked_attrs)
    return _merged
