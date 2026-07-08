"""
@file: session.py
@description: Сессия БД и dependency для FastAPI.
@dependencies: sqlalchemy, app.core.config
@created: 2026-03-23
"""

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings

_settings = get_settings()


def _engine_kwargs(url: str) -> dict:
    kw: dict = {"echo": _settings.debug}
    if url.startswith("sqlite"):
        kw["connect_args"] = {"check_same_thread": False}
        if ":memory:" in url:
            kw["poolclass"] = StaticPool
        else:
            kw["pool_pre_ping"] = True
    else:
        kw["pool_pre_ping"] = True
    return kw


engine = create_engine(_settings.database_url, **_engine_kwargs(_settings.database_url))
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
