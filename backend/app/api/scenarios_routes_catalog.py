"""
@file: scenarios_routes_catalog.py
@description: Каталог сценариев (список и метаданные по slug).
@created: 2026-03-24
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.db.session import get_db
from app.models.user import User
from app.scenarios.registry import get_scenario_with_db, iter_scenario_catalog_metas
from app.scenarios.scenario_ui import merge_scenario_for_api
from app.models.scenario_definition import ScenarioDefinition
from app.schemas.scenarios import ScenarioListItem, ScenarioMarketplaceItem

router = APIRouter()


@router.get("/marketplace", response_model=list[ScenarioMarketplaceItem])
def list_scenario_marketplace(
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> list[ScenarioMarketplaceItem]:
    """Сценарии из БД (конструктор, Robin, рекордер) — для библиотеки и обмена пакетами."""
    rows = (
        db.query(ScenarioDefinition)
        .filter(ScenarioDefinition.is_active.is_(True))
        .order_by(ScenarioDefinition.updated_at.desc())
        .all()
    )
    return [
        ScenarioMarketplaceItem(
            slug=r.slug,
            title=r.title,
            version=r.version,
            scenario_type=r.scenario_type,
            category=r.category,
            source=r.source,
            updated_at=r.updated_at.isoformat() if r.updated_at else "",
        )
        for r in rows
    ]


@router.get("/", response_model=list[ScenarioListItem])
def list_scenarios(
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> list[ScenarioListItem]:
    return [
        ScenarioListItem(**merge_scenario_for_api(dict(s)))
        for s in iter_scenario_catalog_metas(db)
    ]


@router.get("/{slug}", response_model=ScenarioListItem)
def get_scenario_meta(
    slug: str,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> ScenarioListItem:
    s = get_scenario_with_db(db, slug)
    if not s:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Сценарий не найден")
    return ScenarioListItem(**merge_scenario_for_api(dict(s)))
