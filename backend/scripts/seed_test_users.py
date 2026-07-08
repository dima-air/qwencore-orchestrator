"""
@file: seed_test_users.py
@description: Создание/обновление тестовых пользователей в БД (пароли из env).
@dependencies: sqlalchemy, pydantic-settings, app.models.user, app.core.security
@created: 2026-03-24
"""

from __future__ import annotations

import sys
from pathlib import Path

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))


from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.security import hash_password
from app.models.user import User


class SeedTestUsersSettings(BaseSettings):
    """Читает `.env` из каталога `smartlms/backend` при запуске оттуда."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "postgresql+psycopg://smartlms:smartlms@localhost:5432/smartlms"

    test_seed_viewer_login: str = "viewer"
    test_seed_viewer_password: str = ""
    test_seed_operator_login: str = "operator"
    test_seed_operator_password: str = ""


def _upsert(db: Session, login: str, plain_password: str, role: str) -> str:
    row = db.query(User).filter(User.login == login).first()
    hp = hash_password(plain_password)
    if row:
        row.hashed_password = hp
        row.role = role
        row.is_active = True
        return "updated"
    db.add(User(login=login, hashed_password=hp, role=role, is_active=True))
    return "created"


def main() -> int:
    cfg = SeedTestUsersSettings()

    specs: list[tuple[str, str, str]] = []
    vp = cfg.test_seed_viewer_password.strip()
    if vp:
        specs.append((cfg.test_seed_viewer_login.strip(), vp, "user"))
    op = cfg.test_seed_operator_password.strip()
    if op:
        specs.append((cfg.test_seed_operator_login.strip(), op, "admin"))

    if not specs:
        print(
            "Задайте хотя бы один пароль: TEST_SEED_VIEWER_PASSWORD и/или "
            "TEST_SEED_OPERATOR_PASSWORD (см. ../.env.example).",
            file=sys.stderr,
        )
        return 1

    for login, _, _ in specs:
        if not login:
            print("Логин не может быть пустым.", file=sys.stderr)
            return 1

    engine = create_engine(cfg.database_url, pool_pre_ping=True)
    mk_session = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = mk_session()
    try:
        for login, pwd, role in specs:
            action = _upsert(db, login, pwd, role)
            print(f"{action}: login={login!r} role={role!r}")
        db.commit()
    except Exception as e:
        db.rollback()
        print(f"Ошибка БД: {e}", file=sys.stderr)
        return 1
    finally:
        db.close()
        engine.dispose()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
