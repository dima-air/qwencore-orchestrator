"""
@file: webhook_dispatcher.py
@description: Диспетчер вебхуков SmartLMS.
              Отправляет события в Telegram, Mattermost, Microsoft Teams и
              пользовательские JSON-эндпоинты.
              Все каналы активируются через app_settings (webhooks.*).
@created: 2026-04-08
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any

import httpx

logger = logging.getLogger(__name__)


class WebhookEventType(str, Enum):
    SCENARIO_COMPLETED = "scenario.completed"
    SCENARIO_FAILED = "scenario.failed"
    ROBIN_IMPORT_SUCCESS = "robin.import.success"
    ROBIN_IMPORT_FAILED = "robin.import.failed"
    ORCHESTRATOR_QUEUE_FULL = "orchestrator.queue.full"
    SYSTEM_HEALTH_WARN = "system.health.warning"
    SYSTEM_HEALTH_CRIT = "system.health.critical"
    SDO_CONNECTION_DOWN = "sdo.connection.down"
    USER_LOGIN = "user.login"
    BACKUP_COMPLETED = "backup.completed"
    BACKUP_FAILED = "backup.failed"


@dataclass
class WebhookPayload:
    """Стандартизированный payload вебхука."""

    event_type: WebhookEventType
    timestamp: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    source: str = "smartlms"
    severity: str = "info"
    data: dict[str, Any] = field(default_factory=dict)
    title: str = ""
    message: str = ""
    url: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_type": self.event_type,
            "timestamp": self.timestamp,
            "source": self.source,
            "severity": self.severity,
            "title": self.title,
            "message": self.message,
            "url": self.url,
            "data": self.data,
        }


class WebhookDispatcher:
    """
    Диспетчер вебхуков.
    Поддерживаемые каналы: Telegram Bot API, Mattermost, Teams, JSON POST.

    Настройки читаются из app_settings через get_bool_setting/get_str_setting.
    При отсутствии DB-сессии все сеттинги берутся из env/defaults (False/«»).
    """

    def __init__(self, db_session: Any = None) -> None:
        self._db = db_session

    async def dispatch(self, payload: WebhookPayload) -> None:
        """Рассылает вебхук во все настроенные каналы параллельно."""
        tasks: list[Any] = []

        if await self._get_bool("webhooks.telegram.enabled"):
            tasks.append(self._send_telegram(payload))
        if await self._get_bool("webhooks.mattermost.enabled"):
            tasks.append(self._send_mattermost(payload))
        if await self._get_bool("webhooks.teams.enabled"):
            tasks.append(self._send_teams(payload))
        if await self._get_bool("webhooks.custom.enabled"):
            tasks.append(self._send_custom(payload))

        if not tasks:
            return

        results = await asyncio.gather(*tasks, return_exceptions=True)
        for result in results:
            if isinstance(result, Exception):
                logger.warning("Webhook delivery failed: %s", result)

    # ── Telegram ─────────────────────────────────────────────────────────────

    async def _send_telegram(self, payload: WebhookPayload) -> None:
        token = await self._get_str("webhooks.telegram.bot_token")
        chat_id = await self._get_str("webhooks.telegram.chat_id")
        if not token or not chat_id:
            return

        emoji = self._severity_emoji(payload.severity)
        text = (
            f"{emoji} <b>SmartLMS</b>\n\n"
            f"<b>{payload.title}</b>\n"
            f"{payload.message}\n\n"
            f"🕐 {payload.timestamp[:16].replace('T', ' ')}"
        )
        if payload.url:
            text += f"\n🔗 <a href='{payload.url}'>Открыть в SmartLMS</a>"

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"https://api.telegram.org/bot{token}/sendMessage",
                json={
                    "chat_id": chat_id,
                    "text": text,
                    "parse_mode": "HTML",
                    "disable_web_page_preview": True,
                },
                timeout=10.0,
            )
            resp.raise_for_status()

    # ── Mattermost ───────────────────────────────────────────────────────────

    async def _send_mattermost(self, payload: WebhookPayload) -> None:
        webhook_url = await self._get_str("webhooks.mattermost.webhook_url")
        if not webhook_url:
            return

        emoji = self._severity_emoji(payload.severity)
        color = self._severity_color(payload.severity)

        mm_payload: dict[str, Any] = {
            "attachments": [
                {
                    "color": color,
                    "title": f"{emoji} {payload.title}",
                    "text": payload.message,
                    "footer": f"SmartLMS • {payload.timestamp[:16].replace('T', ' ')}",
                    **(
                        {
                            "actions": [
                                {"name": "Открыть", "integration": {"url": payload.url}}
                            ]
                        }
                        if payload.url
                        else {}
                    ),
                }
            ]
        }
        async with httpx.AsyncClient() as client:
            resp = await client.post(webhook_url, json=mm_payload, timeout=10.0)
            resp.raise_for_status()

    # ── Microsoft Teams ──────────────────────────────────────────────────────

    async def _send_teams(self, payload: WebhookPayload) -> None:
        webhook_url = await self._get_str("webhooks.teams.webhook_url")
        if not webhook_url:
            return

        body_items: list[dict[str, Any]] = [
            {
                "type": "TextBlock",
                "text": "🤖 SmartLMS",
                "weight": "Bolder",
                "color": "Accent",
            },
            {
                "type": "TextBlock",
                "text": payload.title,
                "weight": "Bolder",
                "size": "Medium",
                "wrap": True,
            },
            {"type": "TextBlock", "text": payload.message, "wrap": True, "isSubtle": True},
            {
                "type": "FactSet",
                "facts": [
                    {"title": "Событие", "value": str(payload.event_type)},
                    {"title": "Время", "value": payload.timestamp[:16].replace("T", " ")},
                    {"title": "Важность", "value": payload.severity.upper()},
                ],
            },
        ]
        actions: list[dict[str, Any]] = (
            [{"type": "Action.OpenUrl", "title": "Открыть в SmartLMS", "url": payload.url}]
            if payload.url
            else []
        )

        card: dict[str, Any] = {
            "type": "message",
            "attachments": [
                {
                    "contentType": "application/vnd.microsoft.card.adaptive",
                    "content": {
                        "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
                        "type": "AdaptiveCard",
                        "version": "1.4",
                        "body": body_items,
                        "actions": actions,
                    },
                }
            ],
        }
        async with httpx.AsyncClient() as client:
            resp = await client.post(webhook_url, json=card, timeout=10.0)
            resp.raise_for_status()

    # ── Custom JSON POST ─────────────────────────────────────────────────────

    async def _send_custom(self, payload: WebhookPayload) -> None:
        webhook_url = await self._get_str("webhooks.custom.url")
        secret = await self._get_str("webhooks.custom.secret")
        if not webhook_url:
            return

        body_str = json.dumps(payload.to_dict(), default=str, ensure_ascii=False)
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if secret:
            sig = hmac.new(
                secret.encode(), body_str.encode(), hashlib.sha256
            ).hexdigest()
            headers["X-SmartLMS-Signature"] = f"sha256={sig}"

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                webhook_url,
                content=body_str.encode(),
                headers=headers,
                timeout=10.0,
            )
            resp.raise_for_status()

    # ── Helpers ──────────────────────────────────────────────────────────────

    def _severity_emoji(self, severity: str) -> str:
        return {"info": "ℹ️", "warning": "⚠️", "error": "❌", "critical": "🚨"}.get(
            severity, "ℹ️"
        )

    def _severity_color(self, severity: str) -> str:
        return {
            "info": "#2563eb",
            "warning": "#f59e0b",
            "error": "#ef4444",
            "critical": "#7f1d1d",
        }.get(severity, "#6b7280")

    async def _get_bool(self, key: str) -> bool:
        if self._db is None:
            return False
        try:
            from app.services.app_settings_service import get_bool_setting

            return get_bool_setting(key, default=False, db=self._db)
        except Exception:
            return False

    async def _get_str(self, key: str) -> str:
        if self._db is None:
            return ""
        try:
            from app.services.app_settings_service import get_str_setting

            return get_str_setting(key, default="", db=self._db)
        except Exception:
            return ""


# ── Публичные хелперы ────────────────────────────────────────────────────────


async def notify_scenario_completed(
    slug: str,
    title: str,
    duration_sec: float,
    run_id: int,
    db: Any = None,
) -> None:
    """Уведомление о завершении сценария."""
    dispatcher = WebhookDispatcher(db_session=db)
    await dispatcher.dispatch(
        WebhookPayload(
            event_type=WebhookEventType.SCENARIO_COMPLETED,
            severity="info",
            title=f"Сценарий завершён: {title}",
            message=f"Сценарий `{slug}` выполнен успешно за {duration_sec:.1f}с.",
            url=f"/scenario-runs?slug={slug}",
            data={"slug": slug, "run_id": run_id, "duration": duration_sec},
        )
    )


async def notify_scenario_failed(
    slug: str,
    title: str,
    error: str,
    run_id: int,
    db: Any = None,
) -> None:
    """Уведомление об ошибке сценария."""
    dispatcher = WebhookDispatcher(db_session=db)
    await dispatcher.dispatch(
        WebhookPayload(
            event_type=WebhookEventType.SCENARIO_FAILED,
            severity="error",
            title=f"Сценарий упал: {title}",
            message=f"Сценарий `{slug}` завершился с ошибкой:\n{error[:200]}",
            url=f"/scenario-runs?slug={slug}&status=failure",
            data={"slug": slug, "run_id": run_id, "error": error},
        )
    )


async def notify_health_critical(message: str, db: Any = None) -> None:
    """Критическое уведомление о состоянии системы."""
    dispatcher = WebhookDispatcher(db_session=db)
    await dispatcher.dispatch(
        WebhookPayload(
            event_type=WebhookEventType.SYSTEM_HEALTH_CRIT,
            severity="critical",
            title="Критическая ошибка SmartLMS",
            message=message,
        )
    )


async def notify_backup_result(success: bool, details: str, db: Any = None) -> None:
    """Уведомление о результате резервного копирования."""
    dispatcher = WebhookDispatcher(db_session=db)
    await dispatcher.dispatch(
        WebhookPayload(
            event_type=WebhookEventType.BACKUP_COMPLETED if success else WebhookEventType.BACKUP_FAILED,
            severity="info" if success else "error",
            title="Резервное копирование завершено" if success else "Ошибка резервного копирования",
            message=details,
        )
    )
