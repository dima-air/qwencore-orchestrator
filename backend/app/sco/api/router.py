"""
@file: router.py
@description: Сборка HTTP-роутеров модуля СЦО под префиксом /api/sco.
@dependencies: FastAPI
@created: 2026-03-25
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.deps import get_current_user
from app.sco.api import (
    ai,
    dashboard,
    groups,
    import_data,
    llm_admin,
    prompts,
    seed_demo,
    sync,
    upload,
)
from app.sco.api import (
    settings as sco_settings,
)

router = APIRouter(prefix="/sco", tags=["SCO"], dependencies=[Depends(get_current_user)])

router.include_router(dashboard.router)
router.include_router(seed_demo.router)
router.include_router(sync.router)
router.include_router(import_data.router)
router.include_router(upload.router)
router.include_router(ai.router, prefix="/ai")
router.include_router(sco_settings.router)
router.include_router(groups.router)
router.include_router(llm_admin.router, prefix="/llm")
router.include_router(prompts.router, prefix="/prompts")
