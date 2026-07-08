"""
@file: uss_compatibility.py
@description: Проверка compatibility_spec USS (smartlms_min, features_required).
"""

from __future__ import annotations

import re
from typing import Any

from app.core.version import __version__


def _version_tuple(v: str) -> tuple[int, ...]:
    s = (v or "0").strip()
    m = re.match(r"^(\d+)(?:\.(\d+))?(?:\.(\d+))?", s)
    if not m:
        return (0,)
    parts = [int(m.group(1)), int(m.group(2) or 0), int(m.group(3) or 0)]
    return tuple(parts)


def check_uss_compatibility(compatibility_spec: dict[str, Any] | None) -> tuple[bool, list[str]]:
    """
    Возвращает (ok, warnings). ok=False только при жёстком нарушении smartlms_min;
    отсутствующие features — предупреждения (импорт не блокируем).
    """
    warnings: list[str] = []
    if not compatibility_spec:
        return True, warnings
    min_v = str(compatibility_spec.get("smartlms_min") or "").strip()
    if min_v:
        cur = _version_tuple(__version__)
        need = _version_tuple(min_v)
        if cur < need:
            return False, [f"Требуется SmartLMS >= {min_v}, установлено {__version__}"]
    feats = compatibility_spec.get("features_required")
    if isinstance(feats, list):
        for f in feats:
            if isinstance(f, str) and f.strip():
                warnings.append(f"Требуемая возможность (проверьте вручную): {f.strip()}")
    return True, warnings
