"""
@file: executors_api.py
@description: CRUD исполнителей ЕСПП.
@created: 2026-03-28
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_admin
from app.db.session import get_db
from app.models.executor import Executor
from app.models.user import User
from app.schemas.labor import (
    ExecutorCreate,
    ExecutorDedupeResponse,
    ExecutorProvisionResponse,
    ExecutorProvisionSkipped,
    ExecutorRead,
    ExecutorUpdate,
)
from app.services.executor_dedupe import deduplicate_executors_by_display_name
from app.services.executor_smartlms_provision import provision_smartlms_users_from_executors
from app.services.executor_xlsx_import import import_executors_from_bytes

router = APIRouter(prefix="/executors", tags=["executors"])


def _executor_read_for_user(row: Executor, *, mask_password: bool) -> ExecutorRead:
    data = ExecutorRead.model_validate(row)
    if mask_password:
        return data.model_copy(update={"espp_password": ""})
    return data


@router.get("", response_model=list[ExecutorRead])
def list_executors(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[ExecutorRead]:
    if user.role == "admin":
        rows = list(db.scalars(select(Executor).order_by(Executor.display_name)).all())
        return [_executor_read_for_user(r, mask_password=False) for r in rows]
    if user.role == "labor_user":
        stmt = (
            select(Executor)
            .where(Executor.user_id == user.id, Executor.is_active.is_(True))
            .order_by(Executor.display_name)
        )
        rows = list(db.scalars(stmt).all())
        return [_executor_read_for_user(r, mask_password=True) for r in rows]
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Недостаточно прав")


@router.post("", response_model=ExecutorRead, status_code=status.HTTP_201_CREATED)
def create_executor(
    body: ExecutorCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> Executor:
    pid = (body.source_personnel_id or "").strip() or None
    gen = (body.gender or "").strip()[:8] or None
    row = Executor(
        display_name=body.display_name.strip(),
        espp_login=body.espp_login.strip(),
        espp_password=body.espp_password,
        espp_assignee_code=body.espp_assignee_code.strip(),
        source_personnel_id=pid,
        gender=gen,
        user_id=body.user_id,
        notes=body.notes,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@router.patch("/{ex_id}", response_model=ExecutorRead)
def update_executor(
    ex_id: uuid.UUID,
    body: ExecutorUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> Executor:
    row = db.get(Executor, ex_id)
    if not row:
        raise HTTPException(status_code=404, detail="Исполнитель не найден")
    data = body.model_dump(exclude_unset=True)
    if "display_name" in data and data["display_name"] is not None:
        row.display_name = data["display_name"].strip()
    if "espp_login" in data and data["espp_login"] is not None:
        row.espp_login = data["espp_login"].strip()
    if "espp_password" in data and data["espp_password"] is not None:
        row.espp_password = data["espp_password"]
    if "espp_assignee_code" in data and data["espp_assignee_code"] is not None:
        row.espp_assignee_code = data["espp_assignee_code"].strip()
    if "user_id" in data:
        row.user_id = data["user_id"]
    if "is_active" in data and data["is_active"] is not None:
        row.is_active = data["is_active"]
    if "notes" in data:
        row.notes = data["notes"]
    if "source_personnel_id" in data:
        v = data["source_personnel_id"]
        if v is None:
            row.source_personnel_id = None
        else:
            row.source_personnel_id = str(v).strip() or None
    if "gender" in data:
        v = data["gender"]
        if v is None:
            row.gender = None
        else:
            row.gender = str(v).strip()[:8] or None
    db.commit()
    db.refresh(row)
    return row


@router.delete("/{ex_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_executor(
    ex_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> None:
    row = db.get(Executor, ex_id)
    if not row:
        raise HTTPException(status_code=404, detail="Исполнитель не найден")
    db.delete(row)
    db.commit()


@router.post("/deduplicate", response_model=ExecutorDedupeResponse)
def deduplicate_executors(
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> ExecutorDedupeResponse:
    """
    Удалить дубликаты с одинаковым ФИО: оставить запись с полноценным логином ЕСПП (email);
    наряды перепривязать на оставшегося исполнителя.
    """
    out = deduplicate_executors_by_display_name(db)
    db.commit()
    return ExecutorDedupeResponse(
        groups_processed=out.groups_processed,
        executors_removed=out.executors_removed,
        labor_orders_reassigned=out.labor_orders_reassigned,
    )


@router.post("/import-excel", response_model=dict[str, int])
async def import_executors_excel(
    file: UploadFile = File(...),
    sheet_name: str = "Исполнители",
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> dict[str, int]:
    raw = await file.read()
    try:
        imported, updated = import_executors_from_bytes(db, raw, sheet_name=sheet_name)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    db.commit()
    return {"imported": imported, "updated": updated}


@router.post("/provision-smartlms-users", response_model=ExecutorProvisionResponse)
def provision_smartlms_users(
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
    only_active: bool = Query(True, description="Только активные исполнители"),
) -> ExecutorProvisionResponse:
    """Создать пользователей SmartLMS (роль labor_user) по логину/паролю ЕСПП; связать executor.user_id."""
    out = provision_smartlms_users_from_executors(db, only_active=only_active)
    db.commit()
    skipped = [ExecutorProvisionSkipped(**s) for s in out.skipped]
    return ExecutorProvisionResponse(
        created=out.created,
        updated=out.updated,
        linked=out.linked,
        skipped=skipped,
    )
