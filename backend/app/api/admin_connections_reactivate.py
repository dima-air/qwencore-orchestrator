"""
@file: admin_connections_reactivate.py
@description: Массовая реактивация подключений (после мягкого отключения is_active=false).
@dependencies: fastapi, sqlalchemy, models SdoConnection, EsppConnection, ScoAihitConnection
@created: 2026-03-26
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_admin
from app.models.espp_connection import EsppConnection
from app.models.labor_order import LaborOrder
from app.models.sdo_connection import SdoConnection
from app.models.user import User
from app.sco.models import ScoAihitConnection

router = APIRouter(prefix="/admin/connections", tags=["admin-connections"])


class ReactivateAllResponse(BaseModel):
    sdo_reactivated: int
    espp_reactivated: int
    aihit_reactivated: int


class PurgeAllInactiveConnectionsResponse(BaseModel):
    """Безвозвратное удаление отключённых строк (is_active=false) по типам."""

    sdo_deleted: int
    espp_deleted: int
    espp_skipped_with_orders: int
    aihit_deleted: int


def _fix_sdo_default(db: Session) -> None:
    active = (
        db.query(SdoConnection)
        .filter(SdoConnection.is_active.is_(True))
        .order_by(SdoConnection.name.asc())
        .all()
    )
    if not active:
        return
    defaults = [r for r in active if r.is_default]
    if not defaults:
        active[0].is_default = True
        return
    if len(defaults) > 1:
        for r in defaults[1:]:
            r.is_default = False


def _fix_aihit_default(db: Session) -> None:
    active = list(
        db.scalars(
            select(ScoAihitConnection)
            .where(ScoAihitConnection.is_active.is_(True))
            .order_by(ScoAihitConnection.name.asc())
        ).all()
    )
    if not active:
        return
    defs = [r for r in active if r.is_default]
    if not defs:
        active[0].is_default = True
    elif len(defs) > 1:
        for r in defs[1:]:
            r.is_default = False


@router.post("/reactivate-all", response_model=ReactivateAllResponse)
def reactivate_all_inactive_connections(
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> ReactivateAllResponse:
    """
    Установить is_active=true для всех отключённых подключений (СДО, ЕСПП, АИХ ИТ).
    Не создаёт новые строки; при пустой базе счётчики будут нулевыми.
    """
    sdo_n = 0
    for row in db.query(SdoConnection).all():
        if not row.is_active:
            row.is_active = True
            sdo_n += 1

    espp_n = 0
    for row in db.query(EsppConnection).all():
        if not row.is_active:
            row.is_active = True
            espp_n += 1

    aihit_n = 0
    for row in db.scalars(select(ScoAihitConnection)):
        if not row.is_active:
            row.is_active = True
            aihit_n += 1

    _fix_sdo_default(db)
    _fix_aihit_default(db)

    db.commit()

    return ReactivateAllResponse(
        sdo_reactivated=sdo_n,
        espp_reactivated=espp_n,
        aihit_reactivated=aihit_n,
    )


@router.post("/purge-all-inactive", response_model=PurgeAllInactiveConnectionsResponse)
def purge_all_inactive_connections_hard(
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> PurgeAllInactiveConnectionsResponse:
    """
    Удалить из БД все отключённые подключения: СДО, ЕСПП (если нет нарядов учёта), АИХ ИТ.
    ЕСПП с хотя бы одним нарядом в labor_orders пропускаются (без каскадного удаления нарядов).
    """
    sdo_deleted = 0
    for row in db.query(SdoConnection).filter(SdoConnection.is_active.is_(False)).all():
        db.delete(row)
        sdo_deleted += 1

    espp_deleted = 0
    espp_skipped_with_orders = 0
    for row in db.query(EsppConnection).filter(EsppConnection.is_active.is_(False)).all():
        n_orders = (
            db.query(LaborOrder)
            .filter(LaborOrder.espp_connection_id == row.id)
            .count()
        )
        if n_orders > 0:
            espp_skipped_with_orders += 1
            continue
        db.delete(row)
        espp_deleted += 1

    aihit_deleted = 0
    for row in db.scalars(select(ScoAihitConnection).where(ScoAihitConnection.is_active.is_(False))):
        db.delete(row)
        aihit_deleted += 1

    _fix_sdo_default(db)
    _fix_aihit_default(db)
    db.commit()

    return PurgeAllInactiveConnectionsResponse(
        sdo_deleted=sdo_deleted,
        espp_deleted=espp_deleted,
        espp_skipped_with_orders=espp_skipped_with_orders,
        aihit_deleted=aihit_deleted,
    )
