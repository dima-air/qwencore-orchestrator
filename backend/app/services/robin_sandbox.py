"""
@file: robin_sandbox.py
@description: Авто-проверка импортированного Robin-кода без сети: AST security, compile/exec, точка входа.
@dependencies: scenario_sandbox.security_analyzer, browser_scenario.BrowserScenario
@created: 2026-04-10
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

logger = logging.getLogger(__name__)


def check_dynamic_scenario_code(code: str) -> dict[str, Any]:
    """
    Повторяет ключевые шаги ``_run_dynamic_scenario`` без БД и без Playwright:
    security_analyzer → compile/exec → поиск ``run_*`` async или класса ``BrowserScenario``.
    """
    from app.services.browser_scenario import BrowserScenario
    from app.services.scenario_sandbox import security_analyzer

    out: dict[str, Any] = {
        "ok": False,
        "security_ok": False,
        "violations": [],
        "warnings": [],
        "compile_ok": False,
        "entry_point": None,
        "error": None,
    }
    stripped = (code or "").strip()
    if not stripped:
        out["error"] = "empty_code"
        return out

    rep = security_analyzer.analyze(stripped)
    out["violations"] = list(rep.violations)
    out["warnings"] = list(rep.warnings)
    out["security_ok"] = rep.is_safe
    if not rep.is_safe:
        out["error"] = "security"
        return out

    _safe_ns: dict[str, Any] = {"__builtins__": __builtins__, "__name__": "__main__"}
    try:
        code_obj = compile(stripped, "<robin_sandbox>", "exec")
        exec(code_obj, _safe_ns)  # noqa: S102
        out["compile_ok"] = True
    except Exception as e:
        logger.debug("robin_sandbox compile/exec: %s", e)
        out["error"] = f"compile_exec: {e}"
        return out

    for _name, obj in _safe_ns.items():
        if _name.startswith("run_") and callable(obj) and asyncio.iscoroutinefunction(obj):
            out["entry_point"] = "async_run"
            out["ok"] = True
            return out

    for _name, obj in _safe_ns.items():
        if (
            isinstance(obj, type)
            and obj is not BrowserScenario
            and issubclass(obj, BrowserScenario)
        ):
            out["entry_point"] = "browser_scenario"
            out["ok"] = True
            return out

    out["error"] = "no_entry_point"
    return out
