"""
@file: robin_transpiler.py
@description: Генерация Python для динамического сценария из разобранного Robin (.itrobot / .rfs).
@dependencies: browser_scenario, robin_parser, robin_validator.ValidationReport
@created: 2026-04-09
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.services.robin_parser import ParseItrobotResult, ParseRfsResult, RfsAction, collect_rfs_web_actions
from app.services.robin_validator import ValidationReport


def _default_parameters_schema() -> dict:
    return {
        "type": "object",
        "x-propertyOrder": ["content_folder", "excel_filename", "max_rows", "start_row"],
        "properties": {
            "content_folder": {
                "type": "string",
                "default": "",
                "title": "Папка с файлами на сервере API",
            },
            "scorm_directory_bundle_id": {
                "type": "string",
                "default": "",
                "title": "ID загруженной папки (служебно)",
            },
            "excel_filename": {
                "type": "string",
                "default": "",
                "title": "Имя Excel в папке",
            },
            "start_row": {"type": "integer", "default": 2, "minimum": 1, "title": "Первая строка данных"},
            "max_rows": {"type": "integer", "default": 200, "minimum": 1, "title": "Максимум строк"},
        },
    }


def _class_name_from_slug(slug: str) -> str:
    parts = [p for p in re.split(r"[^a-zA-Z0-9]+", slug) if p]
    if not parts:
        return "RobinImported"
    name = "".join(p[0].upper() + p[1:] for p in parts)
    if not name[0].isalpha():
        name = "R" + name
    return name[:80]


def _scenario_type_from_robot(robot_type: str) -> str:
    return "api" if robot_type == "api" else "browser"


def _lines_itrobot_browser(parsed: ParseItrobotResult, class_name: str, title: str) -> str:
    lines_body: list[str] = []
    for i, ba in enumerate(parsed.browser_actions):
        if ba.type == "Web.Navigate":
            url = (ba.text_hint or "").strip()
            lines_body.append(f"        await page.goto({url!r}, wait_until='domcontentloaded')")
        elif ba.type == "Web.SetText":
            xp = ba.xpath or ""
            th = (ba.text_hint or "").strip()
            lines_body.append(f"        await page.fill({xp!r}, {th!r})")
        elif ba.type == "Web.Click":
            xp = ba.xpath or ""
            lines_body.append(f"        await page.click({xp!r})")
        else:
            lines_body.append(f"        # не сгенерировано: {ba.type} (шаг {i + 1})")
    if len(lines_body) == 0:
        lines_body.append(
            "        return {'ok': False, 'message': 'Нет распознанных Web.* действий в .itrobot; проверьте исходник.'}"
        )
    else:
        lines_body.append(
            f"        return {{'ok': True, 'message': {title!r}, 'steps': {len(parsed.browser_actions)}}}"
        )
    body = "\n".join(lines_body)
    return f'''"""
Автогенерация SmartLMS (Robin .itrobot → BrowserScenario).
Исходный robot_type: {parsed.robot_type}
"""
from app.services.browser_scenario import BrowserScenario


class {class_name}(BrowserScenario):
    async def execute(self, page, celery_task, **kwargs):
{body}
'''


def _lines_rfs_browser(web_actions: list[RfsAction], class_name: str, title: str, robot_type: str) -> str:
    lines_body: list[str] = []
    for i, a in enumerate(web_actions):
        if a.exclude:
            continue
        p = a.properties
        atype = a.type
        if atype == "Web.OpenBrowser":
            lines_body.append("        # Web.OpenBrowser — контекст Playwright уже создан")
            continue
        if atype == "Web.Navigate":
            url = (p.get("URL") or p.get("Url") or "").strip()
            if not url:
                url = ""
            lines_body.append(
                f"        await page.goto({url!r} or str(kwargs.get('sdo_base_url', '')), wait_until='domcontentloaded')"
            )
        elif atype == "Web.SetText":
            xp = (p.get("XPath") or p.get("xpath") or "").strip()
            tx = (p.get("Text") or p.get("text") or "").strip()
            lines_body.append(f"        await page.fill({xp!r}, {tx!r})")
        elif atype == "Web.Click":
            xp = (p.get("XPath") or p.get("xpath") or "").strip()
            lines_body.append(f"        await page.click({xp!r})")
        elif atype == "Web.Select":
            xp = (p.get("XPath") or p.get("xpath") or "").strip()
            val = (p.get("Value") or p.get("value") or p.get("Text") or p.get("text") or "").strip()
            lines_body.append(f"        await page.select_option({xp!r}, {val!r})")
        else:
            lines_body.append(f"        # не сгенерировано: {atype} ({a.name}) — шаг {i + 1}")
    if len(lines_body) == 0:
        lines_body.append(
            "        return {'ok': False, 'message': 'Нет узлов Web.* в .rfs; робот может быть API/Excel-only.'}"
        )
    else:
        lines_body.append(
            f"        return {{'ok': True, 'message': {title!r}, 'web_steps': {len(web_actions)}}}"
        )
    body = "\n".join(lines_body)
    return f'''"""
Автогенерация SmartLMS (Robin .rfs → BrowserScenario).
Исходный robot_type: {robot_type}
"""
from app.services.browser_scenario import BrowserScenario


class {class_name}(BrowserScenario):
    async def execute(self, page, celery_task, **kwargs):
{body}
'''


def _lines_api_stub(slug: str, title: str, robot_type: str) -> str:
    safe = re.sub(r"[^a-z0-9_]", "_", slug.lower()).strip("_")
    fn = f"run_{safe}"[:80]
    return f'''"""
Автогенерация SmartLMS: робот классифицирован как API / без Web UI ({robot_type}).
Допишите вызовы SDOClient и работу с Excel по параметрам формы.
"""
from typing import Any, Callable


async def {fn}(body: dict[str, Any], progress_fn: Callable[[int, str], None]) -> dict[str, Any]:
    progress_fn(5, "Старт (заглушка транспилятора Robin)")
    progress_fn(100, "Завершение заглушки")
    return {{
        "ok": True,
        "message": {title!r},
        "note": "Реализуйте логику API по JSON Schema параметров и sharpcode-блокам исходного робота.",
    }}
'''


@dataclass
class TranspileResult:
    generated_code: str
    scenario_type: str
    parameters_schema: dict


class RobinTranspiler:
    def transpile_itrobot(
        self,
        parsed: ParseItrobotResult,
        *,
        slug: str,
        title: str,
        validation: ValidationReport,
    ) -> TranspileResult:
        st = _scenario_type_from_robot(validation.robot_type)
        class_name = _class_name_from_slug(slug)
        if st == "api":
            code = _lines_api_stub(slug, title, validation.robot_type)
            return TranspileResult(
                generated_code=code,
                scenario_type="api",
                parameters_schema=_default_parameters_schema(),
            )
        code = _lines_itrobot_browser(parsed, class_name, title)
        return TranspileResult(
            generated_code=code,
            scenario_type="browser",
            parameters_schema=_default_parameters_schema(),
        )

    def transpile_rfs(
        self,
        parsed: ParseRfsResult,
        *,
        slug: str,
        title: str,
        validation: ValidationReport,
    ) -> TranspileResult:
        st = _scenario_type_from_robot(validation.robot_type)
        class_name = _class_name_from_slug(slug)
        web = collect_rfs_web_actions(parsed.actions)
        if st == "api" or not web:
            code = _lines_api_stub(slug, title, validation.robot_type)
            return TranspileResult(
                generated_code=code,
                scenario_type="api",
                parameters_schema=_default_parameters_schema(),
            )
        code = _lines_rfs_browser(web, class_name, title, validation.robot_type)
        return TranspileResult(
            generated_code=code,
            scenario_type="browser",
            parameters_schema=_default_parameters_schema(),
        )


transpiler = RobinTranspiler()
