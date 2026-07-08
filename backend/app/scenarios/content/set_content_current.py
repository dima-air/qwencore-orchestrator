"""
@file: set_content_current.py
@description: Установка последней версии контента текущей (Doc/set_current.txt).
@created: 2026-03-24
"""

from __future__ import annotations

import httpx

from app.core.config import get_settings
from app.services.httpx_tls import httpx_verify
from app.services.sdo_web import ensure_web_login, lms_do_url


def set_content_current_one(
    client: httpx.Client,
    do_url: str,
    content_id: int,
    *,
    timeout: float = 45.0,
) -> dict[str, object] | None:
    """None = успех; иначе описание ошибки."""
    cid = str(int(content_id))
    try:
        r = client.post(
            do_url,
            data={
                "doaction": "Grid",
                "type": "contentversionlist",
                "id": cid,
                "sort": "name desc",
            },
            timeout=timeout,
        )
        if not r.is_success:
            return {"id": content_id, "error": "grid", "status_code": r.status_code}
        try:
            data = r.json()
        except Exception:
            return {"id": content_id, "error": "invalid_json", "snippet": r.text[:200]}
        versions = data.get("dataset") or []
        if not versions:
            return {"id": content_id, "error": "no_versions"}
        old_version_id = ""
        for v in versions:
            if str(v.get("cviscurrent", "")) == "1":
                old_version_id = str(v.get("id", ""))
                break
        new_raw = versions[0].get("id")
        if new_raw is None or new_raw == "":
            return {"id": content_id, "error": "no_new_version_id"}
        new_version_id = str(new_raw)
        r2 = client.post(
            do_url,
            data={
                "doaction": "SetContentCurrentVersion",
                "oldVersionId": old_version_id,
                "id": new_version_id,
            },
            timeout=timeout,
        )
        if not r2.is_success:
            return {
                "id": content_id,
                "error": "set_current",
                "status_code": r2.status_code,
            }
        return None
    except Exception as e:
        return {"id": content_id, "error": str(e)[:300]}


def run_set_content_current(
    base_url: str,
    web_login: str,
    web_password: str,
    *,
    verify_tls: bool,
    content_ids: list[int],
    timeout: float = 45.0,
) -> dict[str, object]:
    do_url = lms_do_url(base_url)
    updated = 0
    errors: list[dict[str, object]] = []
    verify = httpx_verify(verify_tls, get_settings().sdo_ca_bundle)
    with httpx.Client(verify=verify, timeout=timeout, follow_redirects=True) as client:
        ensure_web_login(client, do_url, web_login, web_password)
        for cid in content_ids:
            err = set_content_current_one(client, do_url, cid, timeout=timeout)
            if err is None:
                updated += 1
            else:
                errors.append(err)
    return {
        "updated": updated,
        "total": len(content_ids),
        "errors": errors[:100],
    }
