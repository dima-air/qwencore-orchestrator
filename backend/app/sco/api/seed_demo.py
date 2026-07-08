"""
@file: seed_demo.py
@description: HTTP POST /api/sco/seed-demo — демо-данные СЦО (только DEBUG и admin).
@dependencies: FastAPI, app.api.deps, app.core.config, app.sco.services.seed_demo
@created: 2026-03-26
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_admin
from app.core.config import get_settings
from app.sco.services.seed_demo import seed_demo_data

router = APIRouter()


@router.post("/seed-demo", dependencies=[Depends(require_admin)])
def post_seed_demo(db: Session = Depends(get_db)) -> dict[str, int | list[str]]:
    """
    Синтетические данные для витрины. По умолчанию отключено (SCO_DEMO_SEED_ENABLED=false).
    Рабочие показатели — только из выгрузок CSV (синхронизация АИХ ИТ) и импорта отчётов.
    """
    settings = get_settings()
    if not settings.sco_demo_seed_enabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Демо-данные СЦО отключены. Используйте синхронизацию CSV и импорт отчётов "
                "(SCO_DEMO_SEED_ENABLED=true только для явной локальной отладки)."
            ),
        )
    if not settings.debug:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Демо-сид доступен только при DEBUG=true",
        )
    return seed_demo_data(db, replace=True)
