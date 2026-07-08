"""
@file: labor.py
@description: API учёта трудозатрат: изменения, предпросмотр, запуск batch.
@created: 2026-03-28
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.api.deps import require_labor_access
from app.db.session import get_db
from app.models.espp_change_cache import EsppChangeCache
from app.models.espp_connection import EsppConnection
from app.models.executor import Executor
from app.models.labor_order import LaborOrder
from app.models.user import User
from app.schemas.labor import (
    LaborBatchRetryResponse,
    LaborChangeItem,
    LaborChangesResponse,
    LaborExecuteRequest,
    LaborExecuteResponse,
    LaborOrderListResponse,
    LaborOrderRead,
    LaborPreviewRequest,
    LaborPreviewResponse,
    merge_labor_process_scope,
)
from app.services.encryption import decrypt_secret
from app.services.espp_changes_service import fetch_change_list
from app.services.espp_diag_logging import espp_user_hint, text_fingerprint
from app.services.labor_service import (
    plan_orders_for_process,
    plan_orders_for_process_group,
    plan_orders_for_subprocess,
    plan_orders_for_system,
    planned_to_dict,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/labor", tags=["labor"])


def _labor_changes_from_db(db: Session, espp_connection_id: uuid.UUID) -> LaborChangesResponse:
    rows = list(
        db.scalars(
            select(EsppChangeCache)
            .where(EsppChangeCache.espp_connection_id == espp_connection_id)
            .order_by(EsppChangeCache.recordid)
        ).all()
    )
    last: datetime | None = max((r.fetched_at for r in rows), default=None)
    items = [LaborChangeItem(recordid=r.recordid, title=r.title or "") for r in rows]
    return LaborChangesResponse(items=items, last_fetched_at=last)


def _decrypt_espp_rest_credentials(conn: EsppConnection) -> tuple[str, str]:
    try:
        user = decrypt_secret(conn.rest_user_enc).strip()
        password = decrypt_secret(conn.rest_password_enc).strip()
    except ValueError as e:
        logger.error(
            "labor_espp: расшифровка секретов подключения не удалась connection_id=%s err=%s",
            conn.id,
            e,
        )
        raise HTTPException(
            status_code=500,
            detail="Не удалось расшифровать EsppUser/EsppPassword (проверьте SDO_ENCRYPTION_KEY).",
        ) from e
    return user, password


@router.get("/changes", response_model=LaborChangesResponse)
def labor_changes(
    espp_connection_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_labor_access),
) -> LaborChangesResponse:
    """Список изменений из локального кеша БД (без запроса к ЕСПП). Обновление — POST /changes/refresh."""
    conn = db.get(EsppConnection, espp_connection_id)
    if not conn or not conn.is_active:
        raise HTTPException(status_code=404, detail="Подключение не найдено")
    return _labor_changes_from_db(db, espp_connection_id)


@router.post("/changes/refresh", response_model=LaborChangesResponse)
def labor_changes_refresh(
    espp_connection_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_labor_access),
) -> LaborChangesResponse:
    """Запрос GetChangeList к ЕСПП и перезапись кеша в БД."""
    conn = db.get(EsppConnection, espp_connection_id)
    if not conn or not conn.is_active:
        raise HTTPException(status_code=404, detail="Подключение не найдено")
    user, password = _decrypt_espp_rest_credentials(conn)
    rest_pu = urlparse(conn.rest_base_url.strip())
    host = rest_pu.netloc or conn.rest_base_url.strip()
    vq = conn.default_view_query or ""
    logger.info(
        "labor_changes_refresh: connection_id=%s name=%r host=%s smartlms_login=%s espp_user=%s",
        conn.id,
        conn.name,
        host,
        current_user.login,
        espp_user_hint(user),
    )
    try:
        raw = fetch_change_list(
            rest_base_url=conn.rest_base_url,
            user=user,
            password=password,
            view_query=conn.default_view_query,
            verify_tls=conn.verify_tls,
            cache_connection_id=conn.id,
            skip_cache=True,
        )
    except Exception as e:
        msg = str(e)
        if "Unauthorized" in msg or "ErrorCode='1'" in msg or 'ErrorCode="1"' in msg:
            logger.error(
                "GetChangeList Unauthorized от ЕСПП: connection_id=%s name=%r host=%s "
                "smartlms_login=%s espp_user=%s password_len=%s view_query_fp16=%s",
                conn.id,
                conn.name,
                host,
                current_user.login,
                espp_user_hint(user),
                len(password),
                text_fingerprint(vq, 16),
            )
            hint = (
                f" ЕСПП ({host}) отклонил учётку {espp_user_hint(user)} (password_len={len(password)}). "
                "Вероятно, пароль REST-учётки устарел на стенде ЕСПП. "
                "Уточните актуальный пароль у администраторов ЕСПП и обновите в "
                "Администрирование → Подключения → ЕСПП → EsppPassword. "
                "Диагностика (из smartlms/backend): "
                '.venv/bin/python scripts/espp_diag.py --from-db "Doc: ЕСПП (hello.py)" --password "НОВЫЙ_ПАРОЛЬ"'
            )
            msg = (msg + hint)[:900]
        raise HTTPException(status_code=502, detail=msg[:900]) from e

    now = datetime.now(UTC)
    db.execute(delete(EsppChangeCache).where(EsppChangeCache.espp_connection_id == conn.id))
    for x in raw:
        if not isinstance(x, dict):
            continue
        rid = str(x.get("recordid", "")).strip()
        if not rid:
            continue
        title = str(x.get("title", "") or "")
        db.add(
            EsppChangeCache(
                espp_connection_id=conn.id,
                recordid=rid[:128],
                title=title,
                fetched_at=now,
            )
        )
    db.commit()
    return _labor_changes_from_db(db, conn.id)


def _planned_orders_for_request(
    db: Session,
    body: LaborPreviewRequest | LaborExecuteRequest,
):
    sn = (body.system_name or "").strip()
    st = (body.system_type or "").strip()
    stc = body.system_task_counts or {}
    if sn and st and any(int(v or 0) > 0 for v in stc.values()):
        return plan_orders_for_system(db, system_name=sn, system_type=st, task_counts=stc)
    pn_group = merge_labor_process_scope(body.process_name, body.process_names)
    if pn_group:
        if len(pn_group) == 1:
            return plan_orders_for_process(
                db,
                catalog_type=body.catalog_type,
                process_name=pn_group[0],
                work_counts=body.work_counts or {},
            )
        return plan_orders_for_process_group(
            db,
            catalog_type=body.catalog_type,
            process_names=pn_group,
            work_counts=body.work_counts or {},
        )
    return plan_orders_for_subprocess(
        db,
        catalog_type=body.catalog_type,
        subprocess_name=(body.subprocess_name or "").strip(),
        work_counts=body.work_counts or {},
    )


def _labor_preview_response(db: Session, body: LaborPreviewRequest) -> LaborPreviewResponse:
    planned = _planned_orders_for_request(db, body)
    return LaborPreviewResponse(
        planned=[planned_to_dict(p) for p in planned],
        total_orders=len(planned),
    )


@router.post("/preview", response_model=LaborPreviewResponse)
def labor_preview(
    body: LaborPreviewRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_labor_access),
) -> LaborPreviewResponse:
    return _labor_preview_response(db, body)


@router.post("/calculate", response_model=LaborPreviewResponse)
def labor_calculate(
    body: LaborPreviewRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_labor_access),
) -> LaborPreviewResponse:
    """Синоним POST **`/preview`** (план: calculate / bin-packing)."""
    return _labor_preview_response(db, body)


@router.post("/execute", response_model=LaborExecuteResponse)
def labor_execute(
    body: LaborExecuteRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_labor_access),
) -> LaborExecuteResponse:
    conn = db.get(EsppConnection, body.espp_connection_id)
    ex = db.get(Executor, body.executor_id)
    if not conn or not conn.is_active:
        raise HTTPException(status_code=404, detail="Подключение ЕСПП не найдено")
    if not ex or not ex.is_active:
        raise HTTPException(status_code=404, detail="Исполнитель не найден")

    planned = _planned_orders_for_request(db, body)
    if not planned:
        raise HTTPException(status_code=400, detail="Пустой план нарядов (проверьте каталог ТНК)")

    batch_id = uuid.uuid4()
    for p in planned:
        db.add(
            LaborOrder(
                batch_id=batch_id,
                status="pending",
                espp_connection_id=conn.id,
                executor_id=ex.id,
                change_recordid=body.change_recordid.strip(),
                subprocess_name=p.subprocess_name,
                work_kind=p.work_kind,
                tnk_catalog_entry_id=p.tnk_catalog_entry_id,
            )
        )
    db.commit()

    from app.tasks.labor_batch import process_labor_batch

    try:
        async_result = process_labor_batch.delay(str(batch_id))
    except Exception:
        logger.exception(
            "labor_execute: не удалось поставить задачу в очередь Celery (брокер/Redis)"
        )
        raise HTTPException(
            status_code=503,
            detail=(
                "Фоновая очередь (Celery/Redis) недоступна. Запустите Redis и воркер "
                "(очередь default, см. docker-compose worker), проверьте CELERY_BROKER_URL. "
                "Для разработки без Redis задайте в smartlms/.env CELERY_TASK_ALWAYS_EAGER=true "
                "(задачи выполняются в процессе API, запрос может быть долгим)."
            ),
        ) from None
    return LaborExecuteResponse(
        batch_id=batch_id,
        task_id=async_result.id,
        orders_created=len(planned),
    )


@router.post("/batches/{batch_id}/retry", response_model=LaborBatchRetryResponse, status_code=202)
def labor_retry_batch(
    batch_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_labor_access),
) -> LaborBatchRetryResponse:
    """
    Повторно поставить в очередь Celery обработку нарядов batch (только строки в статусе pending).
    Нужно, если воркер не был запущен или задача потерялась в брокере.
    """
    pending_stmt = select(func.count()).select_from(LaborOrder).where(
        LaborOrder.batch_id == batch_id,
        LaborOrder.status == "pending",
    )
    pending_n = int(db.scalar(pending_stmt) or 0)
    if pending_n == 0:
        raise HTTPException(
            status_code=400,
            detail="Нет нарядов в статусе pending для этого batch_id",
        )
    from app.tasks.labor_batch import process_labor_batch

    try:
        async_result = process_labor_batch.delay(str(batch_id))
    except Exception:
        logger.exception("labor_retry_batch: не удалось поставить задачу в очередь Celery")
        raise HTTPException(
            status_code=503,
            detail=(
                "Celery/Redis недоступны. Запустите Redis и воркер: "
                ".venv/bin/celery -A app.celery_app:celery_app worker -Q default,celery"
            ),
        ) from None
    return LaborBatchRetryResponse(
        batch_id=batch_id,
        task_id=async_result.id,
        pending_orders=pending_n,
    )


@router.get("/orders", response_model=LaborOrderListResponse)
def labor_orders(
    batch_id: uuid.UUID | None = None,
    limit: int = Query(default=100, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _: User = Depends(require_labor_access),
) -> LaborOrderListResponse:
    stmt = select(LaborOrder).order_by(LaborOrder.created_at.desc())
    count_stmt = select(func.count()).select_from(LaborOrder)
    if batch_id:
        stmt = stmt.where(LaborOrder.batch_id == batch_id)
        count_stmt = count_stmt.where(LaborOrder.batch_id == batch_id)
    total = int(db.scalar(count_stmt) or 0)
    rows = list(db.scalars(stmt.offset(offset).limit(limit)).all())
    return LaborOrderListResponse(
        items=[LaborOrderRead.model_validate(r) for r in rows],
        total=total,
    )
