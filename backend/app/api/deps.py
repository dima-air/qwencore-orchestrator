"""
@file: deps.py
@description: Зависимости FastAPI: БД, текущий пользователь, RBAC.
@created: 2026-03-23
"""

from typing import Any

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import decode_token
from app.db.session import get_db
from app.models.user import User

http_bearer = HTTPBearer(auto_error=False)


def _user_from_bearer(db: Session, creds: HTTPAuthorizationCredentials | None) -> tuple[User, dict[str, Any]]:
    if creds is None or not creds.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Требуется заголовок Authorization: Bearer",
        )
    payload = decode_token(creds.credentials)
    if not payload or "sub" not in payload:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Недействительный токен")
    user = db.query(User).filter(User.login == payload["sub"]).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Пользователь не найден")
    return user, payload


def get_current_user(
    db: Session = Depends(get_db),
    creds: HTTPAuthorizationCredentials | None = Depends(http_bearer),
) -> User:
    user, _payload = _user_from_bearer(db, creds)
    return user


def get_current_user_and_jwt_payload(
    db: Session = Depends(get_db),
    creds: HTTPAuthorizationCredentials | None = Depends(http_bearer),
) -> tuple[User, dict[str, Any]]:
    return _user_from_bearer(db, creds)


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Недостаточно прав")
    return user


def require_labor_access(user: User = Depends(get_current_user)) -> User:
    """Доступ к API учёта трудозатрат: администратор или роль labor_user."""
    if user.role in ("admin", "labor_user"):
        return user
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Недостаточно прав для учёта трудозатрат",
    )
