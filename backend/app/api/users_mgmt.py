"""
@file: users_mgmt.py
@description: CRUD каталога пользователей (только admin).
@dependencies: fastapi, sqlalchemy
@created: 2026-03-27
"""

from __future__ import annotations

import math
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.core.security import hash_password
from app.db.session import get_db
from app.models.user import User
from app.models.user_visit_session import UserVisitSession
from app.schemas.users import (
    UserCreateRequest,
    UserDetailResponse,
    UserListItem,
    UserListResponse,
    UserUpdateRequest,
)

router = APIRouter(prefix="/users", tags=["users"])


def _last_activity_subquery(db: Session):
    return (
        db.query(
            UserVisitSession.user_id.label("uid"),
            func.max(UserVisitSession.last_activity_at).label("last_act"),
        )
        .group_by(UserVisitSession.user_id)
        .subquery()
    )


def _users_base_query(db: Session, search: str, role: str | None):
    q = db.query(User)
    if role:
        q = q.filter(User.role == role)
    if search.strip():
        term = f"%{search.strip().lower()}%"
        q = q.filter(
            or_(
                func.lower(User.login).like(term),
                func.lower(func.coalesce(User.full_name, "")).like(term),
                func.lower(func.coalesce(User.email, "")).like(term),
            )
        )
    return q


@router.get("", response_model=UserListResponse)
def list_users(
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=200),
    search: str = Query("", max_length=200),
    role: str | None = Query(None, max_length=32),
) -> UserListResponse:
    total = _users_base_query(db, search, role).count()
    sub = _last_activity_subquery(db)
    q = (
        _users_base_query(db, search, role)
        .add_columns(sub.c.last_act)
        .outerjoin(sub, User.id == sub.c.uid)
    )
    offset = (page - 1) * limit
    rows = (
        q.order_by(User.login.asc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    users = [
        UserListItem(
            id=u.id,
            login=u.login,
            full_name=u.full_name,
            email=u.email,
            position=u.position,
            role=u.role,
            organization_name=u.organization_name,
            is_active=u.is_active,
            last_activity_at=last_act,
        )
        for u, last_act in rows
    ]
    total_pages = max(1, math.ceil(total / limit)) if total else 1
    return UserListResponse(
        users=users,
        total=total,
        page=page,
        limit=limit,
        total_pages=total_pages,
    )


@router.get("/roles", response_model=list[str])
def list_roles(
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[str]:
    rows = db.query(User.role).distinct().order_by(User.role.asc()).all()
    return [r[0] for r in rows]


@router.post("", response_model=UserDetailResponse, status_code=status.HTTP_201_CREATED)
def create_user(
    body: UserCreateRequest,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> UserDetailResponse:
    if db.query(User).filter(User.login == body.login).first():
        raise HTTPException(status_code=400, detail="Логин уже занят")
    if body.email:
        if db.query(User).filter(User.email == body.email).first():
            raise HTTPException(status_code=400, detail="Email уже занят")
    u = User(
        login=body.login,
        hashed_password=hash_password(body.password),
        role=body.role,
        full_name=body.full_name,
        email=body.email,
        position=body.position,
        organization_name=body.organization_name,
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    return UserDetailResponse(
        id=u.id,
        login=u.login,
        full_name=u.full_name,
        email=u.email,
        position=u.position,
        role=u.role,
        organization_name=u.organization_name,
        is_active=u.is_active,
        created_at=u.created_at,
    )


@router.get("/{user_id}", response_model=UserDetailResponse)
def get_user(
    user_id: uuid.UUID,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> UserDetailResponse:
    u = db.query(User).filter(User.id == user_id).first()
    if not u:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    return UserDetailResponse(
        id=u.id,
        login=u.login,
        full_name=u.full_name,
        email=u.email,
        position=u.position,
        role=u.role,
        organization_name=u.organization_name,
        is_active=u.is_active,
        created_at=u.created_at,
    )


@router.patch("/{user_id}", response_model=UserDetailResponse)
def update_user(
    user_id: uuid.UUID,
    body: UserUpdateRequest,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> UserDetailResponse:
    u = db.query(User).filter(User.id == user_id).first()
    if not u:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    data = body.model_dump(exclude_unset=True)
    if not data:
        raise HTTPException(status_code=400, detail="Нет полей для обновления")
    if "password" in data:
        u.hashed_password = hash_password(data.pop("password"))
    if "email" in data and data["email"]:
        other = (
            db.query(User)
            .filter(User.email == data["email"], User.id != user_id)
            .first()
        )
        if other:
            raise HTTPException(status_code=400, detail="Email уже занят")
    for k, v in data.items():
        setattr(u, k, v)
    db.commit()
    db.refresh(u)
    return UserDetailResponse(
        id=u.id,
        login=u.login,
        full_name=u.full_name,
        email=u.email,
        position=u.position,
        role=u.role,
        organization_name=u.organization_name,
        is_active=u.is_active,
        created_at=u.created_at,
    )


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def deactivate_user(
    user_id: uuid.UUID,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> None:
    u = db.query(User).filter(User.id == user_id).first()
    if not u:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    u.is_active = False
    db.commit()
