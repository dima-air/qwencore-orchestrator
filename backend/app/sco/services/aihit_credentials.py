"""
@file: aihit_credentials.py
@description: Учётные данные для сервера отчётов АИХ ИТ (подключение в БД или .env).
@dependencies: sqlalchemy, app.core.config, app.services.encryption
@created: 2026-03-25
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.services.encryption import decrypt_secret
from app.sco.models import ScoAihitConnection


def get_default_aihit_connection(db: Session) -> ScoAihitConnection | None:
    stmt = (
        select(ScoAihitConnection)
        .where(ScoAihitConnection.is_active.is_(True))
        .order_by(ScoAihitConnection.is_default.desc(), ScoAihitConnection.name)
    )
    return db.execute(stmt).scalars().first()


def resolve_aihit_credentials(db: Session | None) -> tuple[str, str, str, bool]:
    """
    Возвращает (base_url, username, password, verify_tls).
    Приоритет: активное подключение sco_aihit_connections, иначе SMARTLMS .env (sco_aihit_*).
    """
    settings = get_settings()
    host = (settings.sco_aihit_base_url or "http://awhit.gvc.oao.rzd").strip().rstrip("/")
    user = settings.sco_aihit_user or ""
    password = settings.sco_aihit_password or ""
    verify = settings.sco_aihit_verify_tls
    if db is not None:
        conn = get_default_aihit_connection(db)
        if conn is not None:
            host = conn.base_url.strip().rstrip("/")
            user = conn.username
            if conn.password_enc:
                try:
                    password = decrypt_secret(conn.password_enc)
                except ValueError:
                    password = ""
            verify = conn.verify_tls
    return host, user, password, verify
