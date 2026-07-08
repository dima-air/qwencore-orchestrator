"""
@file: sprint5_sdo_list_scenarios.py
@description: Сценарии Sprint 5 — выборки certificates, personGroups, measureProgress (API v2).
@dependencies: app.scenarios.reports.sdo_collection_fetch, app.services.sdo_client
@created: 2026-03-24
"""

from __future__ import annotations

from datetime import date
from typing import Any

from app.scenarios.reports.sdo_collection_fetch import (
    detect_deadline_column,
    fetch_signed_collection,
    filter_rows_overdue_before,
)
from app.services.sdo_client import SDOClient


def run_certificates_export(
    client: SDOClient,
    *,
    max_rows: int = 2000,
    person_id: int | None = None,
) -> dict[str, Any]:
    """
    GET lms/service/v2/certificates — список сертификатов (формат зависит от стенда).
    Опционально personId в query для фильтра по пользователю.
    """
    params: dict[str, Any] = {"limit": int(max_rows)}
    if person_id is not None and int(person_id) > 0:
        params["personId"] = int(person_id)
    return fetch_signed_collection(
        client,
        "lms/service/v2/certificates",
        params,
        max_rows=max_rows,
    )


def run_person_groups_export(
    client: SDOClient,
    *,
    max_rows: int = 2000,
) -> dict[str, Any]:
    """GET lms/service/v2/personGroups — группы пользователей (оргструктура / иерархия на стенде)."""
    params: dict[str, Any] = {"limit": int(max_rows)}
    return fetch_signed_collection(
        client,
        "lms/service/v2/personGroups",
        params,
        max_rows=max_rows,
    )


def run_measure_progress_export(
    client: SDOClient,
    *,
    max_rows: int = 2000,
    measure_id: int | None = None,
    only_overdue: bool = False,
    deadline_column: str = "",
    as_of_date: date | None = None,
) -> dict[str, Any]:
    """
    GET lms/service/v2/measureProgress — прогресс по мероприятиям.
    При only_overdue отбираются строки, где дата в deadline_column (или авто по имени колонки)
    строго раньше as_of_date (по умолчанию — сегодня).
    """
    params: dict[str, Any] = {"limit": int(max_rows)}
    if measure_id is not None and int(measure_id) > 0:
        params["measureId"] = int(measure_id)

    raw = fetch_signed_collection(
        client,
        "lms/service/v2/measureProgress",
        params,
        max_rows=max_rows,
    )
    if not raw["ok"]:
        return raw

    if not only_overdue:
        return raw

    cols = list(raw["column_names"])
    col = (deadline_column or "").strip() or (detect_deadline_column(cols) or "")
    if not col:
        return {
            "ok": False,
            "error": (
                "only_overdue: не найдена колонка с датой. Задайте deadline_column "
                "(имя поля из ответа API) или проверьте заголовки."
            ),
            "column_names": cols,
            "rows": [],
            "total_rows": 0,
        }

    ref = as_of_date or date.today()
    filtered = filter_rows_overdue_before(list(raw["rows"]), deadline_column=col, as_of=ref)
    fnames = list(filtered[0].keys()) if filtered else cols

    return {
        "ok": True,
        "error": None,
        "column_names": fnames,
        "rows": filtered,
        "total_rows": len(filtered),
        "meta": {
            "deadline_column": col,
            "as_of_date": ref.isoformat(),
            "fetched_before_filter": int(raw["total_rows"]),
        },
    }
