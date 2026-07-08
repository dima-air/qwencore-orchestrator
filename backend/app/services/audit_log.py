"""
@file: audit_log.py
@description: Сервис аудит-лога SmartLMS.
              Записывает все критические действия с полным контекстом
              для корпоративного compliance (SOC/SOX/ISO 27001).
@created: 2026-04-08
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app import models

logger = logging.getLogger(__name__)


class AuditAction(str, Enum):
    # Сценарии
    SCENARIO_START = "scenario.start"
    SCENARIO_COMPLETE = "scenario.complete"
    SCENARIO_FAIL = "scenario.fail"
    SCENARIO_CANCEL = "scenario.cancel"

    # Robin
    ROBIN_IMPORT = "robin.import"
    ROBIN_IMPORT_FAIL = "robin.import.fail"

    # Конструктор
    SCENARIO_CREATE = "scenario.create"
    SCENARIO_UPDATE = "scenario.update"
    SCENARIO_DELETE = "scenario.delete"
    SCENARIO_EXPORT = "scenario.export"
    SCENARIO_IMPORT = "scenario.import"

    # Рекордер
    RECORDER_START = "recorder.session.start"
    RECORDER_STOP = "recorder.session.stop"
    RECORDER_SAVE = "recorder.session.save"

    # Подключения
    SDO_CONNECTION_CREATE = "sdo.connection.create"
    SDO_CONNECTION_UPDATE = "sdo.connection.update"
    SDO_CONNECTION_DELETE = "sdo.connection.delete"
    SDO_CONNECTION_TEST = "sdo.connection.test"

    # Пользователи
    USER_LOGIN = "user.login"
    USER_LOGOUT = "user.logout"
    USER_LOGIN_FAIL = "user.login.fail"
    USER_CREATE = "user.create"
    USER_UPDATE = "user.update"
    USER_DEACTIVATE = "user.deactivate"

    # Администрирование
    SETTINGS_UPDATE = "settings.update"
    SECRETS_ACCESS = "secrets.access"

    # Webhook
    WEBHOOK_DISPATCH = "webhook.dispatch"

    # Backup / Recovery
    BACKUP_START = "backup.start"
    BACKUP_COMPLETE = "backup.complete"
    RECOVERY_START = "recovery.start"
    RECOVERY_COMPLETE = "recovery.complete"


class AuditLogger:
    """
    Записывает критические действия в таблицу audit_log.
    Обеспечивает полный trail для корпоративного compliance.

    Ошибки записи в БД логируются, но НЕ поднимаются,
    чтобы не прерывать основной поток выполнения.
    """

    def __init__(self, db: Session) -> None:
        self.db = db

    def log(
        self,
        action: AuditAction,
        user_id: UUID | None,
        resource_type: str | None = None,
        resource_id: str | None = None,
        details: dict[str, Any] | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
        success: bool = True,
        error_message: str | None = None,
    ) -> models.AuditLog | None:
        """Записывает событие аудита. Возвращает созданную запись или None при ошибке."""
        try:
            entry = models.AuditLog(
                action=action.value,
                user_id=user_id,
                resource_type=resource_type,
                resource_id=str(resource_id) if resource_id is not None else None,
                details=details or {},
                ip_address=ip_address,
                user_agent=user_agent,
                success=success,
                error_message=error_message,
                timestamp=datetime.now(timezone.utc),
            )
            self.db.add(entry)
            self.db.commit()
            return entry
        except Exception:
            logger.exception("AuditLogger: failed to write audit entry action=%s", action.value)
            try:
                self.db.rollback()
            except Exception:
                pass
            return None

    # ── Удобные фасады ───────────────────────────────────────────────────────

    def log_scenario_start(
        self,
        slug: str,
        user_id: UUID,
        params_summary: dict[str, Any],
        ip_address: str | None = None,
    ) -> models.AuditLog | None:
        return self.log(
            action=AuditAction.SCENARIO_START,
            user_id=user_id,
            resource_type="scenario",
            resource_id=slug,
            details={"slug": slug, "params_summary": params_summary},
            ip_address=ip_address,
        )

    def log_scenario_complete(
        self,
        slug: str,
        user_id: UUID,
        run_id: int,
        duration_sec: float,
    ) -> models.AuditLog | None:
        return self.log(
            action=AuditAction.SCENARIO_COMPLETE,
            user_id=user_id,
            resource_type="scenario",
            resource_id=slug,
            details={"slug": slug, "run_id": run_id, "duration_sec": round(duration_sec, 2)},
        )

    def log_scenario_fail(
        self,
        slug: str,
        user_id: UUID | None,
        run_id: int,
        error: str,
    ) -> models.AuditLog | None:
        return self.log(
            action=AuditAction.SCENARIO_FAIL,
            user_id=user_id,
            resource_type="scenario",
            resource_id=slug,
            details={"slug": slug, "run_id": run_id},
            success=False,
            error_message=error[:1000],
        )

    def log_secrets_access(
        self,
        user_id: UUID,
        connection_id: str,
        connection_type: str,
        ip_address: str | None = None,
    ) -> models.AuditLog | None:
        """Лог доступа к секретам — критично для SOC/compliance."""
        return self.log(
            action=AuditAction.SECRETS_ACCESS,
            user_id=user_id,
            resource_type=connection_type,
            resource_id=str(connection_id),
            details={"connection_id": str(connection_id), "access_type": "read"},
            ip_address=ip_address,
        )

    def log_user_login(
        self,
        user_id: UUID | None,
        username: str,
        success: bool,
        ip_address: str | None = None,
        user_agent: str | None = None,
        error: str | None = None,
    ) -> models.AuditLog | None:
        return self.log(
            action=AuditAction.USER_LOGIN if success else AuditAction.USER_LOGIN_FAIL,
            user_id=user_id,
            resource_type="user",
            resource_id=username,
            details={"username": username},
            ip_address=ip_address,
            user_agent=user_agent,
            success=success,
            error_message=error,
        )

    def log_settings_update(
        self,
        user_id: UUID,
        keys_changed: list[str],
        ip_address: str | None = None,
    ) -> models.AuditLog | None:
        return self.log(
            action=AuditAction.SETTINGS_UPDATE,
            user_id=user_id,
            resource_type="settings",
            details={"keys_changed": keys_changed},
            ip_address=ip_address,
        )

    def log_sdo_connection(
        self,
        action: AuditAction,
        user_id: UUID,
        connection_id: str,
        connection_name: str,
        ip_address: str | None = None,
    ) -> models.AuditLog | None:
        return self.log(
            action=action,
            user_id=user_id,
            resource_type="sdo_connection",
            resource_id=connection_id,
            details={"connection_name": connection_name},
            ip_address=ip_address,
        )


def get_audit_logger(db: Session) -> AuditLogger:
    """Фабрика — создаёт AuditLogger, связанный с переданной сессией."""
    return AuditLogger(db)
