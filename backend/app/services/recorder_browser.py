"""
@file: recorder_browser.py
@description: Живые сессии Playwright для рекордера: Chromium, захват DOM-событий, скриншоты.
@dependencies: playwright (optional extra [browser])
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
import time
from dataclasses import dataclass, field
from typing import Any, Callable

logger = logging.getLogger(__name__)

try:
    from playwright.async_api import Browser, BrowserContext, Page, Playwright, async_playwright
except ImportError:  # pragma: no cover
    async_playwright = None  # type: ignore[misc, assignment]
    Playwright = Browser = BrowserContext = Page = Any  # type: ignore[misc, assignment]

PLAYWRIGHT_MISSING_MSG = (
    "Пакет playwright не установлен. Установите: pip install playwright && playwright install chromium"
)

# Таймаут неактивности (сек)
_DEFAULT_IDLE_TIMEOUT = int(os.getenv("SMARTLMS_RECORDER_IDLE_SEC", "1800"))
# Проигрывание записанных шагов (сек) — защита от «вечного» ожидания селектора
_REPLAY_STEP_TIMEOUT = float(os.getenv("SMARTLMS_RECORDER_REPLAY_STEP_SEC", "75"))
_REPLAY_TOTAL_TIMEOUT = float(os.getenv("SMARTLMS_RECORDER_REPLAY_TOTAL_SEC", "600"))
_REPLAY_GOTO_MS = int(os.getenv("SMARTLMS_RECORDER_REPLAY_GOTO_MS", "35000"))
_REPLAY_ACTION_MS = int(os.getenv("SMARTLMS_RECORDER_REPLAY_ACTION_MS", "25000"))


def _playwright_available() -> bool:
    return async_playwright is not None


def _escape_selector(sel: str) -> str:
    s = (sel or "").strip()
    if not s:
        return 'body'
    return json.dumps(s)


def _try_get_by_role(payload: dict[str, Any]) -> tuple[str, str] | None:
    """Устойчивый локатор: role + accessible name (aria / placeholder / текст)."""
    tag = str(payload.get("tag") or "").lower()
    role = str(payload.get("role") or "").strip().lower()
    aria = str(payload.get("ariaLabel") or "").strip()
    ph = str(payload.get("placeholder") or "").strip()
    text = str(payload.get("text") or "").strip()
    name_attr = str(payload.get("name") or "").strip()

    sel_opt = str(payload.get("selectedOptionLabel") or "").strip()

    inferred = role
    if not inferred:
        if tag == "button":
            inferred = "button"
        elif tag == "a":
            inferred = "link"
        elif tag in ("textarea", "input"):
            inferred = "textbox"
        elif tag == "select":
            inferred = "combobox"

    if not inferred or inferred not in ("button", "link", "textbox", "combobox"):
        return None

    if inferred in ("button", "link"):
        name = aria or text[:200] or ph
    elif inferred == "combobox":
        # Сначала видимая подпись опции / aria; `name` у <select> часто технический.
        name = aria or sel_opt or name_attr or text[:200]
    else:
        name = aria or ph or name_attr or text[:200]

    if not name:
        return None
    return inferred, name


def _capture_to_playwright(payload: dict[str, Any]) -> tuple[str, str]:
    """Описание и строка Playwright из payload JS."""
    ev = str(payload.get("type") or "")
    tag = str(payload.get("tag") or "").lower()
    sel = str(payload.get("selector") or "")
    text = str(payload.get("text") or "")[:60].replace("\n", " ")
    name = str(payload.get("name") or "")
    value = str(payload.get("value") or "")[:120]
    gbr = _try_get_by_role(payload)

    if ev == "click":
        desc = f"Клик: {tag} «{text}»"
        if gbr:
            r0, n0 = gbr
            code = (
                f"await page.getByRole({json.dumps(r0)}, "
                f"{{ name: {json.dumps(n0)} }}).first.click()"
            )
            return desc, code
        loc = _escape_selector(sel)
        code = f"await page.locator({loc}).first.click()"
        return desc, code
    if ev in ("input", "change"):
        desc = f"Ввод ({tag}): {name or text}"
        if gbr:
            r0, n0 = gbr
            if value:
                code = (
                    f"await page.getByRole({json.dumps(r0)}, "
                    f"{{ name: {json.dumps(n0)} }}).first.fill({json.dumps(value)})"
                )
            else:
                code = (
                    f"await page.getByRole({json.dumps(r0)}, "
                    f"{{ name: {json.dumps(n0)} }}).first.fill(\"\")"
                )
            return desc, code
        loc = _escape_selector(sel)
        if value:
            code = f"await page.locator({loc}).first.fill({json.dumps(value)})"
        else:
            code = f"await page.locator({loc}).first.fill(\"\")"
        return desc, code
    if ev == "submit":
        desc = "Отправка формы"
        loc = _escape_selector(sel)
        code = f"await page.locator({loc}).first.evaluate('el => el.submit()')"
        return desc, code
    desc = f"{ev}: {tag} «{text}»"
    loc = _escape_selector(sel)
    code = f"await page.locator({loc}).first.click()"
    return desc, code


_INJECT_RECORDER_JS = r"""
(() => {
  if (window.__slmsRecorderInstalled) return;
  window.__slmsRecorderInstalled = true;
  function escAttr(s) {
    return String(s).replace(/"/g, '\\"');
  }
  function safeSelector(el) {
    if (!el || !el.tagName) return "";
    var tag = el.tagName.toLowerCase();
    try {
      if (el.id) return "#" + String(el.id);
      var tid = el.getAttribute && el.getAttribute("data-testid");
      if (tid) return '[data-testid="' + escAttr(tid) + '"]';
      if ((tag === "input" || tag === "textarea") && el.placeholder) {
        return tag + '[placeholder="' + escAttr(el.placeholder) + '"]';
      }
      var al = el.getAttribute && el.getAttribute("aria-label");
      if (al && String(al).trim()) return tag + '[aria-label="' + escAttr(al) + '"]';
      if (el.name) return tag + '[name="' + escAttr(el.name) + '"]';
    } catch (e) {}
    return tag;
  }
  function push(e) {
    var t = e.type;
    var target = e.target;
    if (!target || !target.tagName) return;
    if (t === "input" && e.isComposing) return;
    var tag = target.tagName.toLowerCase();
    var sel = safeSelector(target);
    var text = (target.innerText || target.value || "").slice(0, 120);
    var name = target.name || "";
    var value = "";
    if (tag === "input" || tag === "textarea") {
      value = target.value || "";
    }
    var ariaLabel = (target.getAttribute && target.getAttribute("aria-label")) || "";
    var placeholder = (target.placeholder != null && target.placeholder !== "") ? String(target.placeholder) : "";
    var role = (target.getAttribute && target.getAttribute("role")) || "";
    var selectedOptionLabel = "";
    if (tag === "select" && target.options && target.selectedIndex >= 0) {
      var op = target.options[target.selectedIndex];
      selectedOptionLabel = op ? String(op.text || "").trim().slice(0, 120) : "";
    }
    if (window.slmsRecorderPush) {
      window.slmsRecorderPush(JSON.stringify({
        type: t, tag: tag, selector: sel, text: text, name: name, value: value,
        ariaLabel: ariaLabel, placeholder: placeholder, role: role,
        selectedOptionLabel: selectedOptionLabel
      }));
    }
  }
  document.addEventListener("click", push, true);
  document.addEventListener("change", push, true);
  document.addEventListener("input", push, true);
  document.addEventListener("submit", push, true);
})();
"""


@dataclass
class RecorderBrowserSession:
    session_id: str
    playwright_cm: Any
    playwright: Any
    browser: Any
    context: Any
    page: Any
    headed: bool
    last_activity: float = field(default_factory=time.time)
    idle_task: asyncio.Task[None] | None = None


class RecorderBrowserManager:
    """Один Chromium на session_id; захват действий через expose_function + init script."""

    def __init__(self) -> None:
        self._sessions: dict[str, RecorderBrowserSession] = {}
        self._lock = asyncio.Lock()

    def _touch(self, sid: str) -> None:
        s = self._sessions.get(sid)
        if s:
            s.last_activity = time.time()

    async def start(
        self,
        session_id: str,
        target_url: str,
        *,
        headed: bool = True,
        verify_tls: bool = True,
        on_step: Callable[[str, dict[str, Any]], None] | None = None,
        idle_timeout_sec: int = _DEFAULT_IDLE_TIMEOUT,
    ) -> dict[str, Any]:
        if not _playwright_available():
            raise RuntimeError(PLAYWRIGHT_MISSING_MSG)

        async with self._lock:
            if session_id in self._sessions:
                await self._stop_unlocked(session_id)

        pw_cm = async_playwright()
        pw = await pw_cm.__aenter__()
        browser = await pw.chromium.launch(
            headless=not headed,
            args=["--no-sandbox", "--disable-dev-shm-usage"] if not headed else [],
        )
        try:
            context = await browser.new_context(ignore_https_errors=not verify_tls)
            page = await context.new_page()
            page.set_default_timeout(120_000)

            async def _slms_push(payload_json: str) -> None:
                try:
                    payload = json.loads(payload_json)
                    self._touch(session_id)
                    desc, code = _capture_to_playwright(payload)
                    if on_step:
                        on_step(session_id, {
                            "action_description": desc,
                            "playwright_code": code,
                            "kind": "auto_capture",
                            "raw": payload,
                        })
                except Exception as e:  # pragma: no cover
                    logger.warning("recorder push handler: %s", e)

            await page.expose_function("slmsRecorderPush", _slms_push)
            await page.add_init_script(_INJECT_RECORDER_JS)
            await page.goto(target_url, wait_until="domcontentloaded", timeout=120_000)

            async def _idle_watch() -> None:
                while session_id in self._sessions:
                    await asyncio.sleep(30)
                    sess = self._sessions.get(session_id)
                    if not sess:
                        return
                    if time.time() - sess.last_activity > idle_timeout_sec:
                        logger.info("Recorder session %s idle timeout", session_id)
                        try:
                            await self.stop(session_id)
                        except Exception:
                            pass
                        return

            sess = RecorderBrowserSession(
                session_id=session_id,
                playwright_cm=pw_cm,
                playwright=pw,
                browser=browser,
                context=context,
                page=page,
                headed=headed,
            )
            sess.idle_task = asyncio.create_task(_idle_watch())

            async with self._lock:
                self._sessions[session_id] = sess

            pid = None
            try:
                proc = getattr(browser, "_impl_obj", None)
                if proc and getattr(proc, "process", None):
                    pid = proc.process.pid
            except Exception:
                pass

            return {"browser_pid": pid, "headed": headed}
        except Exception:
            try:
                await browser.close()
            except Exception:
                pass
            try:
                await pw_cm.__aexit__(None, None, None)
            except Exception:
                pass
            raise

    async def take_screenshot(self, session_id: str, *, full_page: bool = False) -> bytes:
        async with self._lock:
            sess = self._sessions.get(session_id)
        if not sess:
            raise ValueError("Браузер рекордера не запущен для этой сессии")
        self._touch(session_id)
        return await sess.page.screenshot(full_page=full_page, type="png")

    async def execute_step(self, session_id: str, code: str) -> None:
        """Выполняет async-функцию от page (одна строка или несколько)."""
        async with self._lock:
            sess = self._sessions.get(session_id)
        if not sess:
            raise ValueError("Браузер рекордера не запущен для этой сессии")
        self._touch(session_id)
        page = sess.page
        code = (code or "").strip()
        if not code:
            return
        ns: dict[str, Any] = {"page": page, "asyncio": asyncio}
        wrapped = "\n".join(f"    {line}" for line in code.splitlines())
        exec(
            f"async def _slms_user_step(page):\n{wrapped}\n",
            ns,
            ns,
        )
        fn = ns.get("_slms_user_step")
        if callable(fn):
            await fn(page)

    async def _stop_unlocked(self, session_id: str) -> None:
        sess = self._sessions.pop(session_id, None)
        if not sess:
            return
        if sess.idle_task:
            sess.idle_task.cancel()
            try:
                await sess.idle_task
            except asyncio.CancelledError:
                pass
        try:
            await sess.context.close()
        except Exception:
            pass
        try:
            await sess.browser.close()
        except Exception:
            pass
        try:
            await sess.playwright_cm.__aexit__(None, None, None)
        except Exception:
            pass

    async def stop(self, session_id: str) -> None:
        async with self._lock:
            await self._stop_unlocked(session_id)

    def is_running(self, session_id: str) -> bool:
        return session_id in self._sessions


recorder_browser_manager = RecorderBrowserManager()


async def replay_recorded_steps(
    target_url: str,
    steps: list[dict[str, Any]],
    *,
    headed: bool = False,
    verify_tls: bool = True,
) -> list[dict[str, Any]]:
    """
    Выполняет записанные шаги в новом Chromium (для проверки / авто-запуска).
    Жёсткие таймауты на шаг и в целом, чтобы не зависать на ожидании селектора.
    """
    if not _playwright_available():
        raise RuntimeError(PLAYWRIGHT_MISSING_MSG)

    async def _replay_inner() -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        pw_cm: Any = None
        browser: Any = None
        context: Any = None
        try:
            pw_cm = async_playwright()
            pw = await pw_cm.__aenter__()
            browser = await pw.chromium.launch(
                headless=not headed,
                args=["--no-sandbox", "--disable-dev-shm-usage"],
            )
            context = await browser.new_context(ignore_https_errors=not verify_tls)
            page = await context.new_page()
            page.set_default_timeout(_REPLAY_ACTION_MS)
            logger.info("recorder replay: goto %s", target_url[:120])
            await page.goto(
                target_url,
                wait_until="commit",
                timeout=_REPLAY_GOTO_MS,
            )
            for i, st in enumerate(steps):
                code = (st.get("playwright_code") or "").strip()
                entry: dict[str, Any] = {
                    "step_index": i,
                    "ok": True,
                    "action": st.get("action_description", ""),
                }

                async def _one_step() -> None:
                    if code:
                        ns: dict[str, Any] = {"page": page, "asyncio": asyncio}
                        wrapped = "\n".join(f"    {line}" for line in code.splitlines())
                        exec(
                            f"async def _slms_rep_step(page):\n{wrapped}\n",
                            ns,
                            ns,
                        )
                        await ns["_slms_rep_step"](page)
                    # Скриншот с отдельным таймаутом (тяжёлые страницы)
                    png = await page.screenshot(
                        type="png",
                        timeout=min(20_000, _REPLAY_ACTION_MS),
                    )
                    entry["screenshot_b64"] = base64.b64encode(png).decode("ascii")

                try:
                    logger.info("recorder replay: step %s/%s", i + 1, len(steps))
                    await asyncio.wait_for(_one_step(), timeout=_REPLAY_STEP_TIMEOUT)
                except asyncio.TimeoutError:
                    entry["ok"] = False
                    entry["error"] = (
                        f"Таймаут шага ({int(_REPLAY_STEP_TIMEOUT)} с): селектор не найден или страница слишком долго отвечает"
                    )
                    results.append(entry)
                    logger.warning("recorder replay: step %s timeout", i)
                    break
                except Exception as e:  # pragma: no cover
                    entry["ok"] = False
                    entry["error"] = str(e)[:800]
                    results.append(entry)
                    logger.exception("recorder replay: step %s error", i)
                    break
                results.append(entry)
        finally:
            if context is not None:
                try:
                    await context.close()
                except Exception as e:
                    logger.debug("recorder replay context.close: %s", e)
            if browser is not None:
                try:
                    await browser.close()
                except Exception as e:
                    logger.debug("recorder replay browser.close: %s", e)
            if pw_cm is not None:
                try:
                    await pw_cm.__aexit__(None, None, None)
                except Exception as e:
                    logger.debug("recorder replay playwright stop: %s", e)
        return results

    try:
        return await asyncio.wait_for(_replay_inner(), timeout=_REPLAY_TOTAL_TIMEOUT)
    except asyncio.TimeoutError as e:
        logger.error("recorder replay: total timeout %s s", int(_REPLAY_TOTAL_TIMEOUT))
        raise RuntimeError(
            f"Проигрывание прервано: общий лимит {int(_REPLAY_TOTAL_TIMEOUT)} с исчерпан"
        ) from e


def sanitize_replay_results_for_response(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Убирает base64 из ответа API — иначе огромный JSON подвешивает браузер при res.json()."""
    out: list[dict[str, Any]] = []
    for r in results:
        item = {k: v for k, v in r.items() if k != "screenshot_b64"}
        item["has_screenshot"] = bool(r.get("screenshot_b64"))
        out.append(item)
    return out
