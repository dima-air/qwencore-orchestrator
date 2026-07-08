"""
@file: archive_persons_from_report.py
@description: Архивация persons из JSON-отчёта (фрагмент Doc/РПА-РОБИН-СДО-ТС-0006-ОБЩЕЕ.txt).
@created: 2026-03-23
"""

from __future__ import annotations

from typing import Any

import httpx

from app.services.sdo_client import SDOClient


def parse_report_template_json(payload: Any) -> list[dict[str, Any]]:
    """
    Формат как в исходном скрипте: первый элемент — словарь «индекс колонки → имя поля»,
    остальные — строки (списки значений по индексу).
    """
    if not isinstance(payload, list) or len(payload) < 2:
        return []
    header = payload[0]
    if not isinstance(header, dict):
        return []
    out: list[dict[str, Any]] = []
    for row in payload[1:]:
        new_d: dict[str, Any] = {}
        for k_raw, col_name in header.items():
            name = str(col_name)
            kr = str(k_raw)
            if isinstance(row, list):
                idx = int(kr) if kr.isdigit() else None
                if idx is not None and 0 <= idx < len(row):
                    new_d[name] = row[idx]
            elif isinstance(row, dict):
                if kr in row:
                    new_d[name] = row[kr]
                elif k_raw in row:
                    new_d[name] = row[k_raw]
        out.append(new_d)
    return out


def _person_id_value(row: dict[str, Any], column: str) -> int | None:
    for key in (column, column.upper(), column.lower()):
        if key in row:
            v = row[key]
            if isinstance(v, int) and v >= 1:
                return v
            if isinstance(v, str) and v.strip().isdigit():
                n = int(v.strip())
                return n if n >= 1 else None
    return None


def run_archive_persons_from_report(
    client: SDOClient,
    *,
    report_template_id: int,
    person_id_column: str = "ID",
    max_report_rows: int = 500,
) -> dict[str, object]:
    path = f"lms/service/v2/reportTemplates/{int(report_template_id)}/report/json"
    try:
        r = client.request("GET", path, {})
    except httpx.HTTPError as e:
        return {
            "updated": 0,
            "total": 0,
            "report_data_rows": 0,
            "report_fetched_ok": False,
            "errors": [{"error": f"Запрос отчёта: {e!s}"}],
        }
    if not r.is_success:
        return {
            "updated": 0,
            "total": 0,
            "report_data_rows": 0,
            "report_fetched_ok": False,
            "errors": [
                {
                    "phase": "report",
                    "status_code": r.status_code,
                    "body_snippet": r.text[:400],
                }
            ],
        }
    try:
        payload = r.json()
    except ValueError as e:
        return {
            "updated": 0,
            "total": 0,
            "report_data_rows": 0,
            "report_fetched_ok": False,
            "errors": [{"error": f"JSON отчёта: {e!s}"}],
        }

    all_rows = parse_report_template_json(payload)
    report_data_rows = len(all_rows)
    seen: set[int] = set()
    ids: list[int] = []
    for row in all_rows[:max_report_rows]:
        pid = _person_id_value(row, person_id_column)
        if pid is not None and pid not in seen:
            seen.add(pid)
            ids.append(pid)

    total = len(ids)
    updated = 0
    errors: list[dict[str, object]] = []

    for pid in ids:
        put_path = f"lms/service/v2/persons/{pid}"
        try:
            pr = client.request("PUT", put_path, {"pstatus": 1})
            if pr.is_success:
                updated += 1
            else:
                errors.append(
                    {
                        "person_id": pid,
                        "status_code": pr.status_code,
                        "body_snippet": pr.text[:240],
                    }
                )
        except Exception as e:
            errors.append({"person_id": pid, "error": str(e)[:300]})
        if len(errors) >= 100:
            break

    return {
        "updated": updated,
        "total": total,
        "errors": errors,
        "report_data_rows": report_data_rows,
        "report_fetched_ok": True,
    }
