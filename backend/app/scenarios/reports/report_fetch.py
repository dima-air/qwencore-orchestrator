"""
@file: report_fetch.py
@description: Получение и разбор данных произвольного отчёта СДО (reportTemplates API v2).
@created: 2026-03-23
"""

from __future__ import annotations

from typing import Any

import httpx

from app.scenarios.users.archive_persons_from_report import parse_report_template_json
from app.services.sdo_client import SDOClient


def run_report_fetch(
    client: SDOClient,
    *,
    report_template_id: int,
    max_rows: int = 2000,
) -> dict[str, Any]:
    """
    GET /reportTemplates/{id}/report/json → разбор формата Mirapolis →
    возвращает column_names, rows (max_rows), total_rows.
    """
    path = f"lms/service/v2/reportTemplates/{int(report_template_id)}/report/json"
    try:
        r = client.request("GET", path, {})
    except httpx.HTTPError as e:
        return {
            "ok": False,
            "error": f"Запрос отчёта: {e!s}",
            "column_names": [],
            "rows": [],
            "total_rows": 0,
        }

    if not r.is_success:
        return {
            "ok": False,
            "error": f"HTTP {r.status_code}: {r.text[:400]}",
            "column_names": [],
            "rows": [],
            "total_rows": 0,
        }

    try:
        payload = r.json()
    except ValueError as e:
        return {
            "ok": False,
            "error": f"JSON отчёта: {e!s}",
            "column_names": [],
            "rows": [],
            "total_rows": 0,
        }

    all_rows = parse_report_template_json(payload)
    total_rows = len(all_rows)
    trimmed = all_rows[:max_rows]

    column_names: list[str] = list(trimmed[0].keys()) if trimmed else []

    return {
        "ok": True,
        "error": None,
        "column_names": column_names,
        "rows": trimmed,
        "total_rows": total_rows,
    }
