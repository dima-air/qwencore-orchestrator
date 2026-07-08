"""
@file: sco_aihit_connections.py
@description: CRUD подключений к серверу отчётов АИХ ИТ (модуль СЦО / SSRS NTLM).
@dependencies: FastAPI, SQLAlchemy, Fernet
@created: 2026-03-25
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.db.session import get_db
from app.models.user import User
from app.schemas.sco_aihit_connection import (
    ScoAihitConnectionCreate,
    ScoAihitConnectionRead,
    ScoAihitConnectionUpdate,
)
from app.services.encryption import decrypt_secret, encrypt_secret
from app.sco.models import ScoAihitConnection
from app.sco.services.aihit_probe import probe_ssrs_report_page
from app.sco.services.settings_loader import get_filter_report_path

router = APIRouter(prefix="/sco-aihit-connections", tags=["sco-aihit-connections"])


def _to_read(row: ScoAihitConnection) -> ScoAihitConnectionRead:
    return ScoAihitConnectionRead(
        id=row.id,
        name=row.name,
        base_url=row.base_url,
        username=row.username,
        password_set=bool(row.password_enc),
        is_default=row.is_default,
        is_active=row.is_active,
        verify_tls=row.verify_tls,
        notes=row.notes,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _clear_other_defaults(db: Session, except_id: uuid.UUID | None) -> None:
    stmt = select(ScoAihitConnection).where(ScoAihitConnection.is_default.is_(True))
    if except_id is not None:
        stmt = stmt.where(ScoAihitConnection.id != except_id)
    for r in db.scalars(stmt).all():
        r.is_default = False


def _ensure_single_default(db: Session) -> None:
    """Если несколько default — оставить первое по имени."""
    defs = list(
        db.scalars(
            select(ScoAihitConnection)
            .where(ScoAihitConnection.is_default.is_(True), ScoAihitConnection.is_active.is_(True))
            .order_by(ScoAihitConnection.name)
        ).all()
    )
    if len(defs) <= 1:
        return
    for r in defs[1:]:
        r.is_default = False


@router.get("", response_model=list[ScoAihitConnectionRead])
def list_sco_aihit_connections(
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
    include_inactive: bool = Query(False, description="Показать отключённые (is_active=false)"),
) -> list[ScoAihitConnectionRead]:
    q = select(ScoAihitConnection).order_by(
        ScoAihitConnection.is_active.desc(),
        ScoAihitConnection.is_default.desc(),
        ScoAihitConnection.name.asc(),
    )
    if not include_inactive:
        q = q.where(ScoAihitConnection.is_active.is_(True))
    rows = list(db.scalars(q).all())
    return [_to_read(r) for r in rows]


@router.post("", response_model=ScoAihitConnectionRead, status_code=status.HTTP_201_CREATED)
def create_sco_aihit_connection(
    body: ScoAihitConnectionCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> ScoAihitConnectionRead:
    name = body.name.strip()
    dup = db.scalar(select(ScoAihitConnection).where(ScoAihitConnection.name == name))
    if dup:
        raise HTTPException(status_code=400, detail="Подключение с таким именем уже есть")
    try:
        pwd_enc = encrypt_secret(body.password)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    if body.is_default:
        _clear_other_defaults(db, except_id=None)

    row = ScoAihitConnection(
        name=name,
        base_url=str(body.base_url).strip().rstrip("/"),
        username=body.username.strip(),
        password_enc=pwd_enc,
        is_default=body.is_default,
        is_active=body.is_active,
        verify_tls=body.verify_tls,
        notes=body.notes,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    _ensure_single_default(db)
    db.commit()
    db.refresh(row)
    return _to_read(row)


@router.get("/{conn_id}", response_model=ScoAihitConnectionRead)
def get_sco_aihit_connection(
    conn_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> ScoAihitConnectionRead:
    row = db.get(ScoAihitConnection, conn_id)
    if not row:
        raise HTTPException(status_code=404, detail="Подключение не найдено")
    return _to_read(row)


@router.patch("/{conn_id}", response_model=ScoAihitConnectionRead)
def update_sco_aihit_connection(
    conn_id: uuid.UUID,
    body: ScoAihitConnectionUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> ScoAihitConnectionRead:
    row = db.get(ScoAihitConnection, conn_id)
    if not row:
        raise HTTPException(status_code=404, detail="Подключение не найдено")
    data = body.model_dump(exclude_unset=True)
    if "name" in data and data["name"] is not None:
        nm = data["name"].strip()
        other = db.scalar(
            select(ScoAihitConnection).where(
                ScoAihitConnection.name == nm,
                ScoAihitConnection.id != conn_id,
            )
        )
        if other:
            raise HTTPException(status_code=400, detail="Подключение с таким именем уже есть")
        row.name = nm
    if "base_url" in data and data["base_url"] is not None:
        row.base_url = str(data["base_url"]).strip().rstrip("/")
    if "username" in data and data["username"] is not None:
        row.username = str(data["username"]).strip()
    if "password" in data and data["password"] is not None:
        p = str(data["password"]).strip()
        if p:
            try:
                row.password_enc = encrypt_secret(p)
            except ValueError as e:
                raise HTTPException(status_code=400, detail=str(e)) from e
    if "verify_tls" in data and data["verify_tls"] is not None:
        row.verify_tls = data["verify_tls"]
    if "is_active" in data and data["is_active"] is not None:
        row.is_active = data["is_active"]
        if not row.is_active:
            row.is_default = False
    if "notes" in data:
        row.notes = data["notes"]
    if "is_default" in data and data["is_default"] is not None:
        if data["is_default"] and not row.is_active:
            raise HTTPException(status_code=400, detail="Нельзя назначить по умолчанию отключённое")
        if data["is_default"]:
            _clear_other_defaults(db, except_id=row.id)
        row.is_default = data["is_default"]
    db.commit()
    db.refresh(row)
    _ensure_single_default(db)
    db.commit()
    db.refresh(row)
    return _to_read(row)


@router.delete("/{conn_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_sco_aihit_connection(
    conn_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> None:
    row = db.get(ScoAihitConnection, conn_id)
    if not row:
        raise HTTPException(status_code=404, detail="Подключение не найдено")
    if not row.is_active:
        return None
    row.is_active = False
    row.is_default = False
    db.commit()
    return None


@router.post("/{conn_id}/set-default", response_model=ScoAihitConnectionRead)
def set_default_sco_aihit_connection(
    conn_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> ScoAihitConnectionRead:
    row = db.get(ScoAihitConnection, conn_id)
    if not row:
        raise HTTPException(status_code=404, detail="Подключение не найдено")
    if not row.is_active:
        raise HTTPException(status_code=400, detail="Подключение отключено")
    _clear_other_defaults(db, except_id=row.id)
    row.is_default = True
    db.commit()
    db.refresh(row)
    return _to_read(row)


@router.post("/{conn_id}/test")
def test_sco_aihit_connection(
    conn_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> dict[str, object]:
    row = db.get(ScoAihitConnection, conn_id)
    if not row:
        raise HTTPException(status_code=404, detail="Подключение не найдено")
    if not row.is_active:
        return {"ok": False, "error": "Подключение отключено"}
    if not row.password_enc:
        return {"ok": False, "error": "Пароль не задан"}
    try:
        password = decrypt_secret(row.password_enc)
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    item_path = get_filter_report_path()
    if not item_path:
        return {"ok": False, "error": "В настройках СЦО не задан filter_report_path"}
    return probe_ssrs_report_page(
        row.base_url,
        row.username,
        password,
        verify_tls=row.verify_tls,
        item_path=item_path,
    )
