"""
@file: branding.py
@description: Публичный API брендинга (имя системы, подзаголовок) из app_settings.
@dependencies: fastapi, sqlalchemy
@created: 2026-03-26
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.services.app_settings_service import resolve_app_name, resolve_app_subtitle

router = APIRouter(prefix="/branding", tags=["branding"])


class BrandingResponse(BaseModel):
    app_name: str
    app_subtitle: str


@router.get("", response_model=BrandingResponse)
def get_branding(db: Session = Depends(get_db)) -> BrandingResponse:
    return BrandingResponse(
        app_name=resolve_app_name(db),
        app_subtitle=resolve_app_subtitle(db),
    )
