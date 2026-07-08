"""
@file: measure_enroll.py
@description: Массовая запись / снятие пользователей с мероприятия (measureRegistration API v2).
@created: 2026-03-23
"""

from __future__ import annotations

from typing import Any

import httpx

from app.services.sdo_client import SDOClient


def run_measure_enroll(
    client: SDOClient,
    *,
    measure_id: int,
    person_ids: list[int],
    unenroll: bool = False,
) -> dict[str, Any]:
    """
    Записать (POST) или снять (DELETE) каждый person_id с мероприятия measure_id.

    API: POST/DELETE lms/service/v2/measureRegistration?measureId=N&personId=M
    """
    method = "DELETE" if unenroll else "POST"
    path = "lms/service/v2/measureRegistration"

    total = len(person_ids)
    updated = 0
    errors: list[dict[str, Any]] = []

    for pid in person_ids:
        try:
            r = client.request(method, path, {"measureId": int(measure_id), "personId": int(pid)})
            if r.is_success:
                updated += 1
            else:
                errors.append(
                    {
                        "person_id": pid,
                        "status_code": r.status_code,
                        "body_snippet": r.text[:240],
                    }
                )
        except httpx.HTTPError as e:
            errors.append({"person_id": pid, "error": str(e)[:300]})
        if len(errors) >= 100:
            break

    return {
        "updated": updated,
        "total": total,
        "measure_id": measure_id,
        "action": "unenroll" if unenroll else "enroll",
        "errors": errors[:100],
    }
