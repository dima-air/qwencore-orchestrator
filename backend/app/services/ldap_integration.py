"""
@file: ldap_integration.py
@description: Опциональная интеграция с Active Directory / LDAP (v1.1.0).
              Активируется через app_settings: auth.ldap_enabled = true.
              Пользователи SmartLMS могут войти с корпоративным логином/паролем AD.
              Локальные JWT-аккаунты (bcrypt) остаются как fallback.

              Требует: pip install ".[ldap]"  (ldap3>=2.9.1)
@created: 2026-04-08
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

try:
    import ldap3

    _LDAP3_OK = True
except ImportError:  # pragma: no cover
    _LDAP3_OK = False
    ldap3 = None  # type: ignore[assignment]


class LDAPAuthProvider:
    """
    Провайдер аутентификации через LDAP / Active Directory.

    Режим работы:
    1. Пользователь вводит корпоративный логин + пароль.
    2. SmartLMS делает bind к AD (NTLM / SIMPLE).
    3. При успехе — возвращает dict с атрибутами; caller выдаёт JWT.
    4. Профиль заполняется из атрибутов AD (ФИО, email, dept).

    Fallback: если AD недоступен — caller пробует локальный bcrypt.
    """

    def __init__(self) -> None:
        from app.core.config import get_settings

        self._s = get_settings()

    def is_available(self) -> bool:
        """Проверяет достижимость LDAP-сервера (таймаут 3 с)."""
        if not _LDAP3_OK or not self._s.LDAP_ENABLED:
            return False
        try:
            server = ldap3.Server(
                self._s.LDAP_SERVER,
                port=self._s.LDAP_PORT,
                connect_timeout=3,
            )
            conn = ldap3.Connection(server)
            conn.open()
            conn.close()
            return True
        except Exception:
            return False

    async def authenticate(
        self,
        username: str,
        password: str,
    ) -> dict[str, Any] | None:
        """
        Аутентифицирует пользователя через AD.

        Returns:
            dict с атрибутами пользователя или None (неверный пароль / AD недоступен).
        """
        if not _LDAP3_OK:
            logger.warning("ldap3 not installed — LDAP auth unavailable")
            return None

        s = self._s
        if not s.LDAP_ENABLED:
            return None

        server = ldap3.Server(
            s.LDAP_SERVER,
            port=s.LDAP_PORT,
            use_ssl=s.LDAP_USE_SSL,
            get_info=ldap3.ALL,
        )
        upn = f"{username}@{s.LDAP_DOMAIN}" if "@" not in username else username
        conn: Any = None
        try:
            conn = ldap3.Connection(
                server,
                user=upn,
                password=password,
                auto_bind=ldap3.AUTO_BIND_TLS_BEFORE_BIND,
                authentication=ldap3.NTLM,
            )
            if not conn.bind():
                return None

            conn.search(
                search_base=s.LDAP_BASE_DN,
                search_filter=f"(sAMAccountName={username})",
                attributes=["displayName", "mail", "department", "title", "memberOf"],
            )

            if not conn.entries:
                return None

            entry = conn.entries[0]
            member_of = entry.memberOf.values if entry.memberOf else []

            role = "admin" if s.LDAP_ADMIN_GROUP in str(member_of) else "user"

            return {
                "username": username,
                "display_name": str(entry.displayName),
                "email": str(entry.mail),
                "department": str(entry.department),
                "title": str(entry.title),
                "role": role,
                "auth_source": "ldap",
            }

        except Exception:
            logger.exception("LDAP authenticate error for user=%s", username)
            return None

        finally:
            if conn is not None:
                try:
                    conn.unbind()
                except Exception:
                    pass


# ── Расширение login-эндпоинта (используется в app/api/auth.py) ─────────────


async def login_with_ldap_fallback(
    username: str,
    password: str,
    db: Any,
) -> str | None:
    """
    Расширенная аутентификация: сначала LDAP, затем local bcrypt.

    Returns:
        JWT access-token или None (неверные учётные данные).
    """
    from app.core.config import get_settings
    from app.services.security import create_access_token, verify_password

    s = get_settings()

    # 1. Пробуем LDAP
    if s.LDAP_ENABLED:
        provider = LDAPAuthProvider()
        if provider.is_available():
            ldap_result = await provider.authenticate(username, password)
            if ldap_result:
                user = await _sync_ldap_user(db, ldap_result)
                return create_access_token({"sub": str(user.id)})

    # 2. Fallback: local bcrypt
    from app import models

    user = db.query(models.User).filter_by(username=username).first()
    if user and user.is_active and verify_password(password, user.hashed_password):
        return create_access_token({"sub": str(user.id)})

    return None


async def _sync_ldap_user(db: Any, ldap_data: dict[str, Any]) -> Any:
    """Создаёт или обновляет пользователя из LDAP-данных."""
    from app import models

    user = db.query(models.User).filter_by(username=ldap_data["username"]).first()

    if not user:
        user = models.User(
            username=ldap_data["username"],
            email=ldap_data.get("email", ""),
            display_name=ldap_data.get("display_name", ""),
            role=ldap_data.get("role", "user"),
            is_active=True,
        )
        db.add(user)
    else:
        user.display_name = ldap_data.get("display_name", user.display_name)
        user.email = ldap_data.get("email", user.email)
        user.role = ldap_data.get("role", user.role)

    db.commit()
    db.refresh(user)
    return user
