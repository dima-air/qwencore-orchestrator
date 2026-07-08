"""
@file: espp_diag_logging.py
@description: Безопасные фрагменты для логов ЕСПП: логин без пароля, обрезка body, URL.
@dependencies: logging, hashlib
@created: 2026-03-25
"""

from __future__ import annotations

import hashlib
import logging
from typing import Any
from urllib.parse import urlparse


def espp_user_hint(user: Any) -> str:
    """Идентификатор учётной записи ЕСПП в логах (логин SmartLMS или строка REST), без пароля."""
    if user is None:
        return "?"
    login = getattr(user, "login", None)
    if isinstance(login, str) and login.strip():
        return login.strip()[:128]
    if isinstance(user, str):
        s = user.strip()
        return s[:128] if s else "?"
    return "?"


def body_snippet(text: str | None, max_len: int) -> str:
    if not text:
        return ""
    t = text.strip()
    if max_len <= 0:
        return ""
    if len(t) <= max_len:
        return t
    return t[: max_len - 3] + "..."


def text_fingerprint(s: str, hex_chars: int) -> str:
    """Короткий префикс SHA-256 (для view_query / ключей кеша в логах)."""
    h = hashlib.sha256(s.encode("utf-8")).hexdigest()
    n = max(8, min(hex_chars, len(h)))
    return h[:n]


def log_url_parts(logger: logging.Logger, level: int, prefix: str, url: str) -> None:
    try:
        pu = urlparse(url)
        logger.log(
            level,
            "%s scheme=%s netloc=%s path_len=%s",
            prefix,
            pu.scheme,
            pu.netloc,
            len(pu.path or ""),
        )
    except Exception:
        logger.log(level, "%s (parse url failed)", prefix)
