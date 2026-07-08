"""
@file: health.py
@description: Проверка живости сервиса.
@created: 2026-03-23
"""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.version import __version__
from app.db.session import get_db

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict[str, str]:
    """Liveness: процесс отвечает, без проверки БД (удобно для простого ping)."""
    return {"status": "ok", "version": __version__}


@router.get("/ready")
def ready(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Readiness: доступность PostgreSQL (для orchestrator / Docker healthcheck)."""
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="database_unavailable",
        )
    return {"status": "ready", "database": "ok", "version": __version__}
