"""
@file: executor_smartlms_provision.py
@description: Создание пользователей labor_user по исполнителям ЕСПП и привязка executor.user_id.
@dependencies: sqlalchemy, app.core.security
@created: 2026-03-25
"""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.executor import Executor
from app.models.user import User

_MIN_PASSWORD_LEN = 8
_BOGUS_SHORT_LOGINS = frozenset({"м", "ж", "m", "f"})


@dataclass
class ProvisionOutcome:
    created: int = 0
    updated: int = 0
    linked: int = 0
    skipped: list[dict[str, str]] = field(default_factory=list)


def provision_smartlms_users_from_executors(db: Session, *, only_active: bool = True) -> ProvisionOutcome:
    stmt = select(Executor).order_by(Executor.created_at)
    if only_active:
        stmt = stmt.where(Executor.is_active.is_(True))
    rows = list(db.scalars(stmt).all())
    out = ProvisionOutcome()

    for ex in rows:
        login = (ex.espp_login or "").strip()
        password = ex.espp_password or ""
        if len(login) <= 2 and login.lower() in _BOGUS_SHORT_LOGINS:
            out.skipped.append(
                {
                    "executor_id": str(ex.id),
                    "display_name": ex.display_name,
                    "reason": "Логин похож на колонку «Пол», не учётная запись ЕСПП",
                }
            )
            continue
        if not login:
            out.skipped.append(
                {
                    "executor_id": str(ex.id),
                    "display_name": ex.display_name,
                    "reason": "Пустой логин ЕСПП",
                }
            )
            continue
        if len(password) < _MIN_PASSWORD_LEN:
            out.skipped.append(
                {
                    "executor_id": str(ex.id),
                    "display_name": ex.display_name,
                    "reason": f"Пароль короче {_MIN_PASSWORD_LEN} символов",
                }
            )
            continue

        user = db.scalar(select(User).where(User.login == login))
        if user is not None:
            if user.role not in ("labor_user", "admin"):
                out.skipped.append(
                    {
                        "executor_id": str(ex.id),
                        "display_name": ex.display_name,
                        "reason": "Логин уже занят пользователем с другой ролью",
                    }
                )
                continue
            had_link = ex.user_id is not None
            user.hashed_password = hash_password(password)
            if user.role != "admin":
                user.role = "labor_user"
            ex.user_id = user.id
            out.updated += 1
            if not had_link:
                out.linked += 1
            continue

        new_user = User(
            login=login,
            hashed_password=hash_password(password),
            role="labor_user",
        )
        db.add(new_user)
        db.flush()
        ex.user_id = new_user.id
        out.created += 1
        out.linked += 1

    return out
