"""
@file: orchestrator_chord.py
@description: Celery chord callback — постановка финального run_scenario_task с результатами parallel group.
@dependencies: celery, scenario_dispatcher.run_scenario_task
@created: 2026-04-13
"""

from __future__ import annotations

import json
import logging
from typing import Any

from app.celery_app import celery_app

logger = logging.getLogger(__name__)


def _sanitize_chord_header_results(raw: Any, *, max_items: int = 32, max_str: int = 8000) -> Any:
    if isinstance(raw, list):
        return [_sanitize_chord_header_results(x, max_items=max_items, max_str=max_str) for x in raw[:max_items]]
    if isinstance(raw, dict):
        pairs = list(raw.items())[:max_items]
        return {
            str(k)[:128]: _sanitize_chord_header_results(v, max_items=max_items, max_str=max_str) for k, v in pairs
        }
    if isinstance(raw, str) and len(raw) > max_str:
        return raw[:max_str] + "…"
    return raw


def merge_chord_header_into_body_json(body_json: str, header_results: Any) -> str:
    """Добавляет orchestrator_chord_header_results в JSON тела динамического сценария."""
    try:
        data = json.loads(body_json)
    except json.JSONDecodeError:
        return body_json
    if isinstance(data, dict):
        data["orchestrator_chord_header_results"] = _sanitize_chord_header_results(header_results)
        return json.dumps(data, ensure_ascii=False)
    return body_json


@celery_app.task(
    name="app.tasks.orchestrator_chord.orchestrator_chord_finalize_task",
    max_retries=0,
)
def orchestrator_chord_finalize_task(header_results: Any, async_kw_json: str) -> dict[str, Any]:
    """
    Вызывается Celery после завершения parallel group.
    ``async_kw_json`` — JSON с kwargs для ``run_scenario_task.apply_async`` (до merge body).
    """
    from app.tasks.scenario_dispatcher import run_scenario_task

    try:
        async_kw: dict[str, Any] = json.loads(async_kw_json)
    except json.JSONDecodeError as e:
        logger.exception("orchestrator_chord_finalize_task: invalid async_kw_json")
        return {"ok": False, "error": str(e)}

    args = async_kw.get("args") or []
    if len(args) < 3:
        logger.error("orchestrator_chord_finalize_task: bad args len=%s", len(args))
        return {"ok": False, "error": "bad async_kw args"}

    slug, body_json, run_id = args[0], args[1], args[2]
    merged = merge_chord_header_into_body_json(str(body_json), header_results)
    async_kw = {**async_kw, "args": [slug, merged, run_id]}

    try:
        run_scenario_task.apply_async(**async_kw)
    except Exception as e:
        logger.exception("orchestrator_chord_finalize_task: apply_async failed")
        return {"ok": False, "error": str(e)[:2000]}
    return {"ok": True}
