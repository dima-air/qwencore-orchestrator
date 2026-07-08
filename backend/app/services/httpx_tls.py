"""
@file: httpx_tls.py
@description: Параметр verify для httpx с учётом verify_tls и корпоративного CA-бандла.
@dependencies: нет
@created: 2026-03-24
"""

from __future__ import annotations

from app.core.config import get_settings


def effective_sdo_ca_bundle() -> str:
    """Путь к CA-бандлу из настроек (пусто = системные корни в httpx_verify)."""
    return (get_settings().sdo_ca_bundle or "").strip()


def httpx_verify(verify_tls: bool, ca_bundle: str) -> bool | str:
    """False при отключённой проверке TLS; иначе путь к CA или True (системные корни)."""
    if not verify_tls:
        return False
    b = (ca_bundle or "").strip()
    return b if b else True
