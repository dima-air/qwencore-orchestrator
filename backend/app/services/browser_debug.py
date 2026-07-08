"""
@file: browser_debug.py
@description: Dry-run и отладочные обёртки для BrowserScenario (Robin-транспиляция).
@dependencies: typing
@created: 2026-04-08
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def _safe_repr(obj: Any, max_len: int = 200) -> str:
    try:
        s = repr(obj)
    except Exception:
        s = "<unrepr>"
    return s if len(s) <= max_len else s[: max_len - 3] + "..."


class DryRunLocator:
    """Цепочка locator().click() и т.п. — логирует без выполнения."""

    def __init__(self, owner: "DryRunPage", chain: str) -> None:
        self._owner = owner
        self._chain = chain

    def __getattr__(self, name: str) -> Any:
        async def _async_stub(*args: Any, **kwargs: Any) -> Any:
            self._owner._log(f"{self._chain}.{name}", args, kwargs)
            return self

        def _sync_stub(*args: Any, **kwargs: Any) -> Any:
            self._owner._log(f"{self._chain}.{name}", args, kwargs)
            return self

        # Часто встречающиеся свойства
        if name in ("first", "last", "nth"):
            return lambda *a, **k: DryRunLocator(self._owner, f"{self._chain}.{name}(...)")

        # async по умолчанию для Playwright
        return _async_stub


class DryRunKeyboard:
    def __init__(self, owner: "DryRunPage") -> None:
        self._owner = owner

    async def press(self, *args: Any, **kwargs: Any) -> None:
        self._owner._log("page.keyboard.press", args, kwargs)


class DryRunPage:
    """
    Заглушка Page для dry_run: записывает вызовы в ``steps`` без браузера.
    Покрывает типичные вызовы Robin→Playwright (page.goto, click, fill, locator…).
    """

    def __init__(self) -> None:
        self.steps: list[dict[str, Any]] = []
        self._keyboard = DryRunKeyboard(self)

    def _log(self, action: str, args: tuple[Any, ...], kwargs: dict[str, Any]) -> None:
        self.steps.append(
            {
                "action": action,
                "args": [_safe_repr(a) for a in args],
                "kwargs": {k: _safe_repr(v) for k, v in kwargs.items()},
            }
        )

    @property
    def keyboard(self) -> DryRunKeyboard:
        return self._keyboard

    @property
    def url(self) -> str:
        return "about:blank"

    def __getattr__(self, name: str) -> Any:
        async def _async_stub(*args: Any, **kwargs: Any) -> Any:
            self._log(f"page.{name}", args, kwargs)
            if name in ("query_selector_all",):
                return []
            if name in ("title", "inner_text", "get_attribute", "eval_on_selector_all"):
                return ""
            return None

        return _async_stub

    def locator(self, selector: str, *args: Any, **kwargs: Any) -> DryRunLocator:
        self._log("page.locator", (selector,) + args, kwargs)
        return DryRunLocator(self, f"locator({_safe_repr(selector)})")

    def frame_locator(self, *args: Any, **kwargs: Any) -> DryRunLocator:
        self._log("page.frame_locator", args, kwargs)
        return DryRunLocator(self, "frame_locator(...)")


class ScreenshotDebugLocator:
    """Locator с скриншотом после каждого async-вызова."""

    def __init__(self, loc: Any, after_shot: Any) -> None:
        self._loc = loc
        self._after_shot = after_shot

    def __getattr__(self, name: str) -> Any:
        attr = getattr(self._loc, name)
        if not callable(attr):
            return attr

        async def _wrapped(*args: Any, **kwargs: Any) -> Any:
            result = await attr(*args, **kwargs)
            await self._after_shot()
            return result

        return _wrapped


class ScreenshotDebugPage:
    """
    Обёртка Playwright Page: после каждого async-вызова метода страницы — скриншот.
    ``locator()`` возвращает обёртку с тем же поведением для цепочек .click() и т.д.
    """

    def __init__(self, page: Any, out_dir: Path) -> None:
        self._page = page
        self._out_dir = out_dir
        self._out_dir.mkdir(parents=True, exist_ok=True)
        self._step = 0
        self.paths: list[str] = []

    async def _shot(self) -> None:
        self._step += 1
        path = self._out_dir / f"step_{self._step:04d}.png"
        await self._page.screenshot(path=str(path))
        self.paths.append(str(path))

    def __getattr__(self, name: str) -> Any:
        if name == "locator":
            return self.locator
        attr = getattr(self._page, name)
        if not callable(attr):
            return attr

        async def _wrapped(*args: Any, **kwargs: Any) -> Any:
            result = await attr(*args, **kwargs)
            await self._shot()
            return result

        return _wrapped

    def locator(self, *args: Any, **kwargs: Any) -> ScreenshotDebugLocator:
        inner = self._page.locator(*args, **kwargs)
        return ScreenshotDebugLocator(inner, self._shot)


def debug_screenshots_summary(paths: list[str]) -> list[dict[str, str]]:
    """Сериализуемые записи для result_summary / UI."""
    out: list[dict[str, str]] = []
    for p in paths:
        pp = Path(p)
        out.append({"path": str(pp), "filename": pp.name})
    return out


def planned_steps_json(steps: list[dict[str, Any]]) -> str:
    return json.dumps(steps, ensure_ascii=False, indent=2)[:8000]
