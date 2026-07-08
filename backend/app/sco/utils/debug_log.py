"""
@file: debug_log.py
@description: Отладочные сообщения модуля СЦО (в лог, без файла .cursor).
@dependencies: logging
@created: 2026-03-25
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger("app.sco.debug")


def dbg(
    msg: str,
    data: dict[str, Any] | None = None,
    hypothesis: str = "",
    location: str = "unknown",
) -> None:
    if not logger.isEnabledFor(logging.DEBUG):
        return
    logger.debug("%s [%s] %s %s", location, hypothesis, msg, data or {})
