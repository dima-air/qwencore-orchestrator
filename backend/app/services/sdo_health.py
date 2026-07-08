"""
@file: sdo_health.py
@description: HTTP-проверка доступности СДО и сохранение результата в БД.
@dependencies: httpx, sqlalchemy
@created: 2026-03-24
"""

from datetime import UTC, datetime

import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.sdo_connection import SdoConnection
from app.services.httpx_tls import httpx_verify


def check_connection_http(conn: SdoConnection) -> tuple[bool, int | None, str | None]:
    """GET к корню base_url с учётом verify_tls."""
    url = conn.base_url.rstrip("/") + "/"
    verify = httpx_verify(conn.verify_tls, get_settings().sdo_ca_bundle)
    try:
        with httpx.Client(verify=verify, timeout=15.0) as client:
            r = client.get(url, follow_redirects=True)
            ok = r.status_code < 500
            msg = "OK" if ok else f"HTTP {r.status_code}"
            return ok, r.status_code, msg
    except Exception as e:
        return False, None, str(e)[:500]


def persist_health_result(
    db: Session,
    conn: SdoConnection,
    ok: bool,
    *,
    commit: bool = True,
) -> None:
    conn.last_health_check = datetime.now(UTC)
    conn.last_health_status = "ok" if ok else "fail"
    if commit:
        db.commit()
