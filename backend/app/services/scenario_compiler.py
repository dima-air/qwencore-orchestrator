"""
@file: scenario_compiler.py
@description: Компиляция definition_json конструктора (узлы Vue Flow) в Python — зеркало логики ScenarioBuilderView.buildPython.
@dependencies: json-словарь nodes/edges/variables
@created: 2026-04-10
"""

from __future__ import annotations

import json
import re
from typing import Any

# Безопасные идентификаторы для подстановки в генерируемый Python (переменные сценария, ключи kwargs)
_SAFE_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_MAX_KWARG_KEY_LEN = 64


def _safe_ident(name: str, *, max_len: int = 128) -> bool:
    s = (name or "").strip()
    if not s or len(s) > max_len:
        return False
    return bool(_SAFE_IDENT_RE.match(s))


def _emit_str_literal(val: Any) -> str:
    return json.dumps("" if val is None else str(val))


def _emit_fill_value_expr(cfg: dict[str, Any]) -> str:
    """Второй аргумент page.fill: литерал, переменная сценария или kwargs."""
    mode = str(cfg.get("value_mode") or "literal").strip().lower()
    if mode == "variable":
        vn = str(cfg.get("value_variable") or "").strip()
        if _safe_ident(vn):
            return f"str({vn})"
        return '""'
    if mode == "kwarg":
        key = str(cfg.get("value_kwarg_key") or "").strip()
        if not _safe_ident(key, max_len=_MAX_KWARG_KEY_LEN):
            return '""'
        return f"str(kwargs.get({json.dumps(key)}, \"\"))"
    return _emit_str_literal(cfg.get("value"))


def _emit_url_or_selector_arg(cfg: dict[str, Any], *, key: str = "url") -> str:
    """Один строковый аргумент: URL/sелектор — литерал, переменная или kwargs (для goto и т.д.)."""
    mode = str(cfg.get("url_mode") or "literal").strip().lower()
    if mode == "variable":
        vn = str(cfg.get("url_variable") or "").strip()
        if _safe_ident(vn):
            return f"str({vn})"
        return '""'
    if mode == "kwarg":
        kk = str(cfg.get("url_kwarg_key") or "").strip()
        if not _safe_ident(kk, max_len=_MAX_KWARG_KEY_LEN):
            return '""'
        return f"str(kwargs.get({json.dumps(kk)}, \"\"))"
    return _emit_str_literal(cfg.get(key))


def _slug_from_title(title: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")
    s = re.sub(r"_+", "_", s)
    return s or "scenario"


def _indent_extra(text: str, spaces: int) -> str:
    """Добавить отступ ко всем непустым строкам (вложение тела в ``execute``)."""
    if not text.strip():
        return text
    pad = " " * spaces
    return "\n".join(pad + line if line.strip() else line for line in text.splitlines())


def _builder_scenario_class_name(slug: str) -> str:
    """Валидный идентификатор класса для динамического сценария с браузером."""
    base = (slug or "scenario").strip()
    if not base[:1].isalpha() and not base.startswith("_"):
        base = "scn_" + base
    name = "BuilderScenario_" + base
    return name if name.isidentifier() else "BuilderScenario_dyn"


def _keyboard_key_literal(key: str) -> str:
    """Ключ для page.keyboard.press: буквы, цифры, F1-F24, модификаторы через +."""
    k = (key or "").strip()
    if not k or len(k) > 48:
        return "Enter"
    if not re.match(r"^[-\w+]+$", k):
        return "Enter"
    return k


def _emit_step(step_type: str, label: str, cfg: dict[str, Any]) -> str:
    pad = "    "
    lbl = label or step_type
    if step_type == "browser.goto":
        return f'{pad}# {lbl}\n{pad}await page.goto({_emit_url_or_selector_arg(cfg)})'
    if step_type == "browser.click":
        return f'{pad}# {lbl}\n{pad}await page.click({json.dumps(cfg.get("url") or "")})'
    if step_type == "browser.fill":
        return (
            f'{pad}# {lbl}\n'
            f'{pad}await page.fill({json.dumps(cfg.get("url") or "")}, '
            f'{_emit_fill_value_expr(cfg)})'
        )
    if step_type == "browser.press":
        kk = _keyboard_key_literal(str(cfg.get("key") or "Enter"))
        return f'{pad}# {lbl}\n{pad}await page.keyboard.press({json.dumps(kk)})'
    if step_type == "browser.select_option":
        sel = json.dumps(cfg.get("url") or "")
        opt_mode = str(cfg.get("option_mode") or "value").strip().lower()
        if opt_mode == "label":
            opt = json.dumps(cfg.get("option_value") or "")
            return f'{pad}# {lbl}\n{pad}await page.select_option({sel}, label={opt})'
        opt = json.dumps(cfg.get("option_value") or "")
        return f'{pad}# {lbl}\n{pad}await page.select_option({sel}, value={opt})'
    if step_type == "browser.upload":
        return (
            f'{pad}# {lbl}\n'
            f'{pad}await page.set_input_files({json.dumps(cfg.get("url") or "")}, '
            f'files={json.dumps(cfg.get("path") or "")})'
        )
    if step_type == "browser.download":
        save_path = json.dumps(cfg.get("path") or "/tmp/download.bin")
        click_sel = json.dumps(cfg.get("url") or "")
        return (
            f"{pad}# {lbl}\n"
            f"{pad}async with page.expect_download() as _dl_info:\n"
            f"{pad}    await page.click({click_sel})\n"
            f"{pad}_download = await _dl_info.value\n"
            f"{pad}await _download.save_as({save_path})"
        )
    if step_type == "browser.wait":
        return (
            f'{pad}# {lbl}\n'
            f'{pad}await page.wait_for_selector({json.dumps(cfg.get("url") or "")}, '
            f'timeout={int(cfg.get("timeout") or 30000)})'
        )
    if step_type == "browser.get_text":
        return (
            f'{pad}# {lbl}\n'
            f'{pad}{cfg.get("variable") or "text"} = await page.inner_text('
            f'{json.dumps(cfg.get("url") or "")})'
        )
    if step_type == "browser.screenshot":
        return (
            f'{pad}# {lbl}\n'
            f'{pad}await page.screenshot(path={json.dumps(cfg.get("path") or "/tmp/screenshot.png")}, '
            f'full_page={"True" if cfg.get("full_page") else "False"})'
        )
    if step_type == "api.get":
        return (
            f'{pad}# {lbl}\n'
            f'{pad}async with httpx.AsyncClient() as _c:\n'
            f'{pad}    {cfg.get("variable") or "resp"} = await _c.get({json.dumps(cfg.get("url") or "")})'
        )
    if step_type == "api.post":
        return (
            f'{pad}# {lbl}\n'
            f'{pad}async with httpx.AsyncClient() as _c:\n'
            f'{pad}    {cfg.get("variable") or "resp"} = await _c.post('
            f'{json.dumps(cfg.get("url") or "")}, json={json.dumps(cfg.get("body") or {})})'
        )
    if step_type == "file.read_excel":
        return (
            f'{pad}# {lbl}\n'
            f'{pad}{cfg.get("variable") or "df"} = pd.read_excel({json.dumps(cfg.get("path") or "")})'
        )
    if step_type == "file.write_excel":
        return (
            f'{pad}# {lbl}\n'
            f'{pad}{cfg.get("variable") or "df"}.to_excel({json.dumps(cfg.get("path") or "")}, index=False)'
        )
    if step_type == "ai.prompt":
        return (
            f'{pad}# {lbl}\n'
            f'{pad}{cfg.get("variable") or "ai_result"} = await ollama_chat('
            f'system_prompt={json.dumps(cfg.get("system") or "")}, '
            f'user_message={json.dumps(cfg.get("prompt") or "")})'
        )
    if step_type == "ai.browser_agent":
        return (
            f'{pad}# {lbl} (Browser Agent)\n'
            f'{pad}agent_result = await browser_use_agent.execute_task('
            f'task_description={json.dumps(cfg.get("task") or "")}, '
            f'target_url={json.dumps(cfg.get("url") or "")})'
        )
    if step_type == "control.set_var":
        return f'{pad}# {lbl}\n{pad}{cfg.get("variable") or "var"} = {json.dumps(cfg.get("value") or "")}'
    if step_type == "control.log":
        return (
            f'{pad}# {lbl}\n'
            f'{pad}if progress_fn: progress_fn({int(cfg.get("progress") or 0)}, '
            f'{json.dumps(cfg.get("message") or "")})'
        )
    if step_type == "control.delay":
        return f'{pad}# {lbl}\n{pad}await asyncio.sleep({float(cfg.get("seconds") or 1)})'
    return f"{pad}# TODO: {lbl}\n{pad}pass"


def _emit_graph_walk(
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]],
    *,
    start_id: str = "start",
) -> str:
    """Обход графа от start: линейные шаги, ветвления condition, тело цикла loop."""

    by_id: dict[str, dict[str, Any]] = {}
    for n in nodes:
        if isinstance(n, dict) and n.get("id") is not None:
            by_id[str(n["id"])] = n

    edge_list = [e for e in edges if isinstance(e, dict)]

    def outgoing(source_id: str) -> list[dict[str, Any]]:
        return [e for e in edge_list if str(e.get("source") or "") == source_id]

    def first_outgoing(source_id: str) -> str | None:
        outs = outgoing(source_id)
        if not outs:
            return None
        t = outs[0].get("target")
        return str(t) if t is not None else None

    def outgoing_by_handle(source_id: str, handle: str) -> str | None:
        for e in edge_list:
            if str(e.get("source") or "") != source_id:
                continue
            if str(e.get("sourceHandle") or "") == handle:
                t = e.get("target")
                return str(t) if t is not None else None
        return None

    emitted: set[str] = set()

    def walk(cur: str | None, indent: str) -> str:
        if not cur or cur == "end":
            return ""
        n = by_id.get(cur)
        if not n:
            return ""
        nt = str(n.get("type") or "")

        if nt == "start":
            nx = first_outgoing(cur)
            return walk(nx, indent) if nx else ""

        if cur in emitted:
            return ""

        if nt == "condition":
            data = n.get("data") if isinstance(n.get("data"), dict) else {}
            cfg = data.get("config") if isinstance(data.get("config"), dict) else {}
            expr = str(cfg.get("expression") or "True")
            te = outgoing_by_handle(cur, "true") or outgoing_by_handle(cur, "t")
            fe = outgoing_by_handle(cur, "false") or outgoing_by_handle(cur, "f")
            emitted.add(cur)
            s = f"{indent}if ({expr}):\n"
            s += walk(te, indent + "    ") if te else f"{indent}    pass\n"
            s += f"{indent}else:\n"
            s += walk(fe, indent + "    ") if fe else f"{indent}    pass\n"
            return s

        if nt == "loop":
            data = n.get("data") if isinstance(n.get("data"), dict) else {}
            cfg = data.get("config") if isinstance(data.get("config"), dict) else {}
            items_var = str(cfg.get("items_variable") or "items")
            item_var = str(cfg.get("item_variable") or "item")
            nx = first_outgoing(cur)
            emitted.add(cur)
            s = f"{indent}for {item_var} in {items_var}:\n"
            s += walk(nx, indent + "    ") if nx else f"{indent}    pass\n"
            return s

        emitted.add(cur)
        data = n.get("data") if isinstance(n.get("data"), dict) else {}
        step_type = str(data.get("stepType") or "")
        label = str(data.get("label") or step_type)
        cfg = data.get("config") if isinstance(data.get("config"), dict) else {}
        if step_type:
            line = _emit_step(step_type, label, cfg)
        else:
            line = f"    # TODO: {label}\n    pass"
        outs = outgoing(cur)
        if not outs:
            return line
        nxt = str(outs[0].get("target") or "")
        rest = walk(nxt, indent)
        return f"{line}\n\n{rest}" if rest else line

    body = walk(start_id, "    ")
    if body.strip():
        return body

    blocks: list[str] = []
    for n in nodes:
        if not isinstance(n, dict):
            continue
        nt = str(n.get("type") or "")
        if nt in ("start", "end"):
            continue
        data = n.get("data") if isinstance(n.get("data"), dict) else {}
        st = str(data.get("stepType") or "")
        label = str(data.get("label") or st)
        cfg = data.get("config") if isinstance(data.get("config"), dict) else {}
        if st:
            blocks.append(_emit_step(st, label, cfg))
        else:
            blocks.append(f"    # TODO: {label}\n    pass")
    return "\n\n".join(blocks) if blocks else "    pass"


def compile_definition_to_python(
    definition_json: dict[str, Any],
    *,
    title: str = "Сценарий",
    scenario_type: str = "browser",
) -> str:
    """
    Строит модуль с ``async def run_<slug>(body, progress_fn)`` по полям ``nodes``, ``edges``, ``variables``
    (как при сохранении из **ScenarioBuilderView**).     Порядок шагов — обход графа от ``start``.
    """

    nodes_raw = definition_json.get("nodes") or []
    edges_raw = definition_json.get("edges") or []
    variables = definition_json.get("variables") or []

    nodes: list[dict[str, Any]] = [n if isinstance(n, dict) else {} for n in nodes_raw]
    edges: list[dict[str, Any]] = [e if isinstance(e, dict) else {} for e in edges_raw]

    non_bound: list[dict[str, Any]] = []
    for n in nodes:
        nt = n.get("type") or ""
        if nt in ("start", "end"):
            continue
        non_bound.append(n)

    var_lines: list[str] = []
    for v in variables:
        if not isinstance(v, dict):
            continue
        name = (v.get("name") or "var").strip() or "var"
        desc = str(v.get("description") or "")
        dv = v.get("default_value")
        var_lines.append(f"    {name} = {json.dumps(dv)}  # {desc}")
    var_block = "\n".join(var_lines) if var_lines else "    pass"

    steps = _emit_graph_walk(nodes, edges)

    need_browser = any(
        str((n.get("data") or {}).get("stepType") or "").startswith("browser.") for n in non_bound
    )
    need_httpx = any(str((n.get("data") or {}).get("stepType") or "").startswith("api.") for n in non_bound)
    need_pd = any(str((n.get("data") or {}).get("stepType") or "").startswith("file.") for n in non_bound)
    need_ai = any((n.get("data") or {}).get("stepType") == "ai.prompt" for n in non_bound)
    need_agent = any((n.get("data") or {}).get("stepType") == "ai.browser_agent" for n in non_bound)

    imports: list[str] = ["import asyncio"]
    if need_httpx:
        imports.append("import httpx")
    if need_pd:
        imports.append("import pandas as pd")
    if need_browser:
        imports.append("from app.services.browser_scenario import BrowserScenario")
    if need_ai:
        imports.append("from app.services.ollama_client import ollama_chat")
    if need_agent:
        imports.append("from app.services.browser_use_agent import browser_use_agent")

    slug = _slug_from_title(title)
    imports_block = "\n".join(imports)

    if need_browser:
        # run_* без браузера: шаги используют ``page``, которого нет — только класс BrowserScenario.
        cls_name = _builder_scenario_class_name(slug)
        var_in_execute = _indent_extra(var_block, 4)
        steps_in_execute = _indent_extra(steps, 4)
        return f'''"""
Сценарий: {title}
Тип: {scenario_type}
Создан: SmartLMS Конструктор
"""
{imports_block}


class {cls_name}(BrowserScenario):
    async def execute(self, page, celery_task, **kwargs) -> dict:
        """{title}"""
        progress_fn = kwargs.get("progress_fn")

        # Переменные
{var_in_execute}

        # Шаги
{steps_in_execute}

        if progress_fn:
            progress_fn(100, "Завершено")
        return {{"status": "success"}}
'''

    return f'''"""
Сценарий: {title}
Тип: {scenario_type}
Создан: SmartLMS Конструктор
"""
{imports_block}


async def run_{slug}(body: dict, progress_fn=None) -> dict:
    """{title}"""

    # Переменные
{var_block}

    # Шаги
{steps}

    if progress_fn:
        progress_fn(100, "Завершено")
    return {{"status": "success"}}
'''
