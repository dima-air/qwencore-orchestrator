"""
@file: prompts.py
@description: CRUD API для каталога промптов модуля СЦО (sco_prompt_templates).
@dependencies: FastAPI, SQLAlchemy
@created: 2025-03-17
"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select

from app.db.session import SessionLocal
from app.sco.models import ScoPromptTemplate
from app.sco.services.prompt_seed import reset_sco_prompt_templates

router = APIRouter()


class PromptIn(BaseModel):
    slug: str
    name: str
    category: str  # system, summary, analysis, custom
    content: str


class PromptOut(BaseModel):
    id: int
    slug: str
    name: str
    category: str
    content: str
    is_default: bool
    created_at: str
    updated_at: str


def _to_out(p: ScoPromptTemplate) -> dict:
    return {
        "id": p.id,
        "slug": p.slug,
        "name": p.name,
        "category": p.category,
        "content": p.content,
        "is_default": p.is_default == 1,
        "created_at": p.created_at,
        "updated_at": p.updated_at,
    }


@router.get("")
async def list_prompts(category: str | None = Query(None)):
    with SessionLocal() as session:
        stmt = select(ScoPromptTemplate).order_by(ScoPromptTemplate.category, ScoPromptTemplate.id)
        if category:
            stmt = stmt.where(ScoPromptTemplate.category == category)
        rows = session.execute(stmt).scalars().all()
        return [_to_out(r) for r in rows]


@router.post("")
async def create_prompt(body: PromptIn):
    now = datetime.now(timezone.utc).isoformat()
    with SessionLocal() as session:
        existing = session.execute(
            select(ScoPromptTemplate).where(ScoPromptTemplate.slug == body.slug)
        ).scalar_one_or_none()
        if existing:
            raise HTTPException(409, f"Промпт с slug '{body.slug}' уже существует")
        p = ScoPromptTemplate(
            slug=body.slug,
            name=body.name,
            category=body.category,
            content=body.content,
            is_default=0,
            created_at=now,
            updated_at=now,
        )
        session.add(p)
        session.commit()
        session.refresh(p)
        return _to_out(p)


@router.put("/{prompt_id}")
async def update_prompt(prompt_id: int, body: PromptIn):
    now = datetime.now(timezone.utc).isoformat()
    with SessionLocal() as session:
        p = session.get(ScoPromptTemplate, prompt_id)
        if not p:
            raise HTTPException(404, "Промпт не найден")
        dup = session.execute(
            select(ScoPromptTemplate).where(
                ScoPromptTemplate.slug == body.slug,
                ScoPromptTemplate.id != prompt_id,
            )
        ).scalar_one_or_none()
        if dup:
            raise HTTPException(409, f"Slug '{body.slug}' уже занят")
        p.slug = body.slug
        p.name = body.name
        p.category = body.category
        p.content = body.content
        p.updated_at = now
        session.commit()
        session.refresh(p)
        return _to_out(p)


@router.delete("/{prompt_id}")
async def delete_prompt(prompt_id: int):
    with SessionLocal() as session:
        p = session.get(ScoPromptTemplate, prompt_id)
        if not p:
            raise HTTPException(404, "Промпт не найден")
        if p.is_default == 1:
            raise HTTPException(400, "Нельзя удалить дефолтный промпт")
        session.delete(p)
        session.commit()
        return {"ok": True}


@router.post("/{prompt_id}/set-default")
async def set_default(prompt_id: int):
    with SessionLocal() as session:
        p = session.get(ScoPromptTemplate, prompt_id)
        if not p:
            raise HTTPException(404, "Промпт не найден")
        for row in session.execute(
            select(ScoPromptTemplate).where(ScoPromptTemplate.category == p.category)
        ).scalars():
            row.is_default = 0
        p.is_default = 1
        session.commit()
        session.refresh(p)
        return _to_out(p)


@router.post("/reset-defaults")
async def reset_defaults():
    """Восстанавливает стандартные промпты СЦО."""
    with SessionLocal() as session:
        reset_sco_prompt_templates(session)

    with SessionLocal() as session:
        rows = session.execute(
            select(ScoPromptTemplate).order_by(ScoPromptTemplate.category, ScoPromptTemplate.id)
        ).scalars().all()
        return [_to_out(r) for r in rows]
