"""
@file: delete_loaded_files.py
@description: Удаление загруженных файлов через /lms/Do (DeleteEntityAction).
@created: 2026-03-24
"""

from __future__ import annotations

import httpx

from app.core.config import get_settings
from app.services.httpx_tls import httpx_verify
from app.services.sdo_web import ensure_web_login, lms_do_url


def delete_loaded_file_one(client: httpx.Client, do_url: str, fid: int) -> dict[str, object] | None:
    """None = успех, иначе описание ошибки."""
    try:
        r = client.post(
            do_url,
            data={
                "deleteType": "loadedfile",
                "deleteId": str(int(fid)),
                "doaction": "DeleteEntityAction",
            },
        )
        if r.is_success:
            return None
        return {
            "id": fid,
            "status_code": r.status_code,
            "body_snippet": r.text[:240],
        }
    except Exception as e:
        return {"id": fid, "error": str(e)[:300]}


def run_delete_loaded_files(
    base_url: str,
    web_login: str,
    web_password: str,
    *,
    verify_tls: bool,
    file_ids: list[int],
    timeout: float = 45.0,
) -> dict[str, object]:
    do_url = lms_do_url(base_url)
    deleted = 0
    errors: list[dict[str, object]] = []
    verify = httpx_verify(verify_tls, get_settings().sdo_ca_bundle)
    with httpx.Client(verify=verify, timeout=timeout, follow_redirects=True) as client:
        ensure_web_login(client, do_url, web_login, web_password)
        for fid in file_ids:
            err = delete_loaded_file_one(client, do_url, fid)
            if err is None:
                deleted += 1
            else:
                errors.append(err)
    return {
        "deleted": deleted,
        "total": len(file_ids),
        "errors": errors[:100],
    }
