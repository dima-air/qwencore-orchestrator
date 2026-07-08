"""
@file: navigator.py
@description: API Navigator — справочник по Mirapolis v2 и сценариям SmartLMS (без LLM).
@created: 2026-03-23
"""

from fastapi import APIRouter, Depends, Query

from app.api.deps import require_admin
from app.models.user import User
from app.schemas.navigator import NavigatorCatalog, NavigatorSearchResult
from app.services.api_navigator_catalog import build_navigator_catalog, search_catalog

router = APIRouter(prefix="/navigator", tags=["navigator"])


@router.get("/catalog", response_model=NavigatorCatalog)
def get_navigator_catalog(_: User = Depends(require_admin)) -> NavigatorCatalog:
    """Полный статический каталог (для UI и будущего RAG)."""
    return build_navigator_catalog()


@router.get("/search", response_model=NavigatorSearchResult)
def search_navigator(
    _: User = Depends(require_admin),
    q: str = Query("", min_length=0, max_length=200, description="Поиск по сценариям, модулям Mirapolis, эндпоинтам"),
    limit: int = Query(30, ge=1, le=100),
) -> NavigatorSearchResult:
    """Простой поиск по подстрокам (все токены должны встречаться в записи)."""
    return search_catalog(build_navigator_catalog(), q, limit=limit)
