"""
@file: auth.py
@description: Вход, выход и выдача JWT (jti = сессия мониторинга).
@created: 2026-03-23
"""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user_and_jwt_payload
from app.core.config import get_settings
from app.core.security import create_access_token, verify_password
from app.db.session import get_db
from app.models.user import User
from app.models.user_visit_session import UserVisitSession
from app.rate_limit import limiter
from app.schemas.auth import LoginRequest, Token

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=Token)
@limiter.limit("20/minute")
def login(request: Request, body: LoginRequest, db: Session = Depends(get_db)) -> Token:
    user = db.query(User).filter(User.login == body.login).first()
    if not user or not verify_password(body.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Неверный логин или пароль",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Учётная запись отключена",
        )
    session_id = uuid.uuid4()
    now = datetime.now(UTC)
    sess = UserVisitSession(
        id=session_id,
        user_id=user.id,
        login_at=now,
        last_activity_at=now,
        ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    db.add(sess)
    db.commit()
    token = create_access_token(
        user.login,
        extra={"role": user.role, "jti": str(session_id)},
    )
    settings = get_settings()
    expires_in = int(settings.access_token_expire_minutes * 60)
    return Token(access_token=token, expires_in=expires_in)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    db: Session = Depends(get_db),
    pair: tuple[User, dict] = Depends(get_current_user_and_jwt_payload),
) -> Response:
    user, payload = pair
    jti = payload.get("jti")
    if jti:
        try:
            sid = uuid.UUID(str(jti))
        except (ValueError, TypeError):
            return Response(status_code=status.HTTP_204_NO_CONTENT)
        sess = (
            db.query(UserVisitSession)
            .filter(UserVisitSession.id == sid, UserVisitSession.user_id == user.id)
            .first()
        )
        if sess and sess.logout_at is None:
            sess.logout_at = datetime.now(UTC)
            db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
