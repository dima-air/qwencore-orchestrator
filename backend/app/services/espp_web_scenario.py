"""
@file: espp_web_scenario.py
@description: ESPP Web: создание наряда SM9 через Playwright (APIRequest контекста браузера).
@dependencies: browser_scenario, espp_sm9_flow
@created: 2026-03-25
"""

from __future__ import annotations

from typing import Any

from app.services.browser_scenario import BrowserScenario
from app.services.espp_sm9_flow import PlaywrightSm9Port, run_sm9_order


class EsppWebOrderScenario(BrowserScenario):
    """Перенос цепочки create_task: login → csrf → наряд → поиск ТНК → взять/выполнить/закрыть."""

    _KW_KEYS = frozenset(
        {
            "web_base_url",
            "login",
            "password",
            "recordid",
            "process",
            "subprocess",
            "tnk_name",
            "assignment",
            "assignee",
            "resolution",
            "full_description",
            "short_description",
        }
    )

    async def execute(self, page: Any, celery_task: Any, **kwargs: Any) -> dict[str, Any]:
        kw = {k: v for k, v in kwargs.items() if k in self._KW_KEYS}
        if celery_task is not None:
            try:
                celery_task.update_state(
                    state="PROGRESS",
                    meta={"pct": 5, "message": "ЕСПП Web: сессия SM9"},
                )
            except Exception:
                pass
        port = PlaywrightSm9Port(page.context.request)
        return await run_sm9_order(port, **kw)
