"""
@file: sdo_health.py
@description: Периодическая проверка активных подключений СДО.
@created: 2026-03-24
"""

from app.celery_app import celery_app
from app.db.session import SessionLocal
from app.models.sdo_connection import SdoConnection
from app.services.sdo_health import check_connection_http, persist_health_result


@celery_app.task(name="app.tasks.sdo_health.check_all_sdo_connections")
def check_all_sdo_connections() -> dict[str, int]:
    db = SessionLocal()
    checked = 0
    try:
        conns = db.query(SdoConnection).filter(SdoConnection.is_active.is_(True)).all()
        for conn in conns:
            ok, *_ = check_connection_http(conn)
            persist_health_result(db, conn, ok, commit=False)
            checked += 1
        db.commit()
        return {"checked": checked}
    finally:
        db.close()
