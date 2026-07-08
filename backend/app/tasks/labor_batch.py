"""
@file: labor_batch.py
@description: Фоновое создание нарядов ЕСПП по плану (batch_id).
@dependencies: celery, sqlalchemy
@created: 2026-03-28
"""

from __future__ import annotations

import asyncio
import logging
import re
import uuid
from typing import Any

import httpx

from app.celery_app import celery_app
from app.db.session import SessionLocal
from app.models.espp_connection import EsppConnection
from app.models.executor import Executor
from app.models.labor_order import LaborOrder
from app.models.tnk_catalog_entry import TnkCatalogEntry
from app.services.espp_sm9_flow import HttpxSm9Port, run_sm9_order
from app.services.httpx_tls import effective_sdo_ca_bundle, httpx_verify

logger = logging.getLogger(__name__)


def _strip_html(html: str, max_len: int = 8000) -> str:
    t = re.sub(r"<[^>]+>", " ", html)
    t = re.sub(r"\s+", " ", t).strip()
    return t[:max_len]


@celery_app.task(bind=True, name="app.tasks.labor_batch.process_labor_batch")
def process_labor_batch(self, batch_id: str) -> dict[str, Any]:
    bid = uuid.UUID(batch_id)
    db = SessionLocal()
    errors: list[str] = []
    ok = 0
    failed = 0
    try:
        orders = (
            db.query(LaborOrder)
            .filter(LaborOrder.batch_id == bid, LaborOrder.status == "pending")
            .order_by(LaborOrder.created_at.asc())
            .all()
        )
        total = len(orders)
        if total == 0:
            return {"ok": True, "processed": 0, "message": "Нет заказов в статусе pending"}

        logger.info(
            "process_labor_batch start batch_id=%s pending_orders=%s transport=httpx/HttpxSm9Port",
            batch_id,
            total,
        )

        conn = db.query(EsppConnection).filter(EsppConnection.id == orders[0].espp_connection_id).first()
        ex = db.query(Executor).filter(Executor.id == orders[0].executor_id).first()
        if not conn or not ex:
            for o in orders:
                o.status = "failed"
                o.error_message = "Подключение или исполнитель не найдены"
            db.commit()
            return {"ok": False, "error": "connection_or_executor_missing"}

        login = ex.espp_login
        password = ex.espp_password
        assignee = ex.espp_assignee_code

        verify = httpx_verify(conn.verify_tls, effective_sdo_ca_bundle())
        timeout = httpx.Timeout(300.0, connect=60.0)

        for i, order in enumerate(orders):
            pct = int(100 * i / max(total, 1))
            self.update_state(
                state="PROGRESS",
                meta={"pct": pct, "message": f"Наряд {i + 1} из {total}"},
            )
            entry = None
            if order.tnk_catalog_entry_id:
                entry = (
                    db.query(TnkCatalogEntry)
                    .filter(TnkCatalogEntry.id == order.tnk_catalog_entry_id)
                    .first()
                )
            if not entry:
                order.status = "failed"
                order.error_message = "Строка каталога ТНК не найдена"
                failed += 1
                db.commit()
                continue

            try:
                with httpx.Client(verify=verify, timeout=timeout, follow_redirects=True) as client:
                    port = HttpxSm9Port(client)
                    res = asyncio.run(
                        run_sm9_order(
                            port,
                            web_base_url=conn.web_base_url,
                            login=login,
                            password=password,
                            recordid=order.change_recordid,
                            process=entry.process_name,
                            subprocess=entry.subprocess_name,
                            tnk_name=entry.tnk_name,
                            assignment=entry.assignment,
                            assignee=assignee,
                            resolution=entry.resolution or "",
                            full_description=entry.full_description or "",
                            short_description=entry.short_description or "",
                        )
                    )
                order.result_log = _strip_html(str(res.get("result_text", "")))
                oid = res.get("orderid")
                if oid:
                    order.external_order_id = str(oid)[:128]
                if res.get("result_status") == 2:
                    order.status = "success"
                    ok += 1
                else:
                    order.status = "failed"
                    order.error_message = (order.result_log or "Ошибка ЕСПП")[:4000]
                    failed += 1
            except Exception as e:
                order.status = "failed"
                order.error_message = str(e)[:4000]
                failed += 1
            order.celery_task_id = self.request.id
            db.commit()

        self.update_state(state="PROGRESS", meta={"pct": 100, "message": "Завершено"})
        return {"ok": True, "success": ok, "failed": failed, "batch_id": batch_id}
    except Exception as e:
        logger.exception("process_labor_batch fatal batch_id=%s", batch_id)
        errors.append(str(e))
        try:
            db.rollback()
            stuck = (
                db.query(LaborOrder)
                .filter(LaborOrder.batch_id == bid, LaborOrder.status == "pending")
                .all()
            )
            msg = f"Сбой воркера Celery: {str(e)[:3500]}"
            for o in stuck:
                o.status = "failed"
                o.error_message = msg[:4000]
            if stuck:
                db.commit()
        except Exception:
            logger.exception("process_labor_batch: не удалось пометить pending как failed")
            db.rollback()
        return {"ok": False, "errors": errors}
    finally:
        db.close()
