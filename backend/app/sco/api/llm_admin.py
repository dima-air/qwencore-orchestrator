"""
@file: llm_admin.py
@description: CRUD API для LLM-провайдеров модуля СЦО (sco_llm_providers).
@dependencies: FastAPI, SQLAlchemy, httpx, Fernet
@created: 2025-03-17
"""

from __future__ import annotations

from datetime import datetime, timezone

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from app.db.session import SessionLocal
from app.services.encryption import decrypt_secret, encrypt_secret
from app.sco.models import ScoLlmProvider

router = APIRouter()


class ProviderIn(BaseModel):
    name: str
    api_base: str
    api_key: str = ""
    model_name: str
    temperature: float = 0.3
    max_tokens: int | None = None


class ProviderOut(BaseModel):
    id: int
    name: str
    api_base: str
    api_key_set: bool
    model_name: str
    temperature: float
    max_tokens: int | None
    is_active: bool
    created_at: str


def _api_key_plain(p: ScoLlmProvider) -> str:
    if not p.api_key_enc:
        return ""
    try:
        return decrypt_secret(p.api_key_enc)
    except ValueError:
        return ""


def _to_out(p: ScoLlmProvider) -> dict:
    return {
        "id": p.id,
        "name": p.name,
        "api_base": p.api_base,
        "api_key_set": bool(p.api_key_enc),
        "model_name": p.model_name,
        "temperature": p.temperature,
        "max_tokens": p.max_tokens,
        "is_active": p.is_active == 1,
        "created_at": p.created_at,
    }


@router.get("/providers")
async def list_providers():
    with SessionLocal() as session:
        rows = session.execute(select(ScoLlmProvider).order_by(ScoLlmProvider.id)).scalars().all()
        return [_to_out(r) for r in rows]


@router.post("/providers")
async def create_provider(body: ProviderIn):
    now = datetime.now(timezone.utc).isoformat()
    with SessionLocal() as session:
        key_enc = encrypt_secret(body.api_key) if body.api_key.strip() else None
        p = ScoLlmProvider(
            name=body.name,
            api_base=body.api_base,
            api_key_enc=key_enc,
            model_name=body.model_name,
            temperature=body.temperature,
            max_tokens=body.max_tokens,
            is_active=0,
            created_at=now,
        )
        session.add(p)
        session.commit()
        session.refresh(p)
        return _to_out(p)


@router.put("/providers/{provider_id}")
async def update_provider(provider_id: int, body: ProviderIn):
    with SessionLocal() as session:
        p = session.get(ScoLlmProvider, provider_id)
        if not p:
            raise HTTPException(404, "Провайдер не найден")
        p.name = body.name
        p.api_base = body.api_base
        if body.api_key.strip():
            p.api_key_enc = encrypt_secret(body.api_key)
        p.model_name = body.model_name
        p.temperature = body.temperature
        p.max_tokens = body.max_tokens
        session.commit()
        session.refresh(p)
        return _to_out(p)


@router.delete("/providers/{provider_id}")
async def delete_provider(provider_id: int):
    with SessionLocal() as session:
        p = session.get(ScoLlmProvider, provider_id)
        if not p:
            raise HTTPException(404, "Провайдер не найден")
        if p.is_active:
            raise HTTPException(400, "Нельзя удалить активного провайдера")
        session.delete(p)
        session.commit()
        return {"ok": True}


@router.post("/providers/{provider_id}/activate")
async def activate_provider(provider_id: int):
    with SessionLocal() as session:
        p = session.get(ScoLlmProvider, provider_id)
        if not p:
            raise HTTPException(404, "Провайдер не найден")
        for row in session.execute(select(ScoLlmProvider)).scalars():
            row.is_active = 0
        p.is_active = 1
        session.commit()
        session.refresh(p)
        return _to_out(p)


@router.post("/providers/{provider_id}/test")
async def test_provider(provider_id: int):
    with SessionLocal() as session:
        p = session.get(ScoLlmProvider, provider_id)
        if not p:
            raise HTTPException(404, "Провайдер не найден")
        api_base = p.api_base
        api_key = _api_key_plain(p)
        model_name = p.model_name

    url = f"{api_base.rstrip('/')}/v1/chat/completions"
    headers: dict[str, str] = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    payload = {
        "model": model_name,
        "messages": [{"role": "user", "content": "Ответь одним словом: привет"}],
        "max_tokens": 32,
        "temperature": 0.1,
    }

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            reply = data.get("choices", [{}])[0].get("message", {}).get("content", "")
            return {"ok": True, "reply": reply.strip()[:200]}
    except httpx.HTTPStatusError as e:
        return {"ok": False, "error": f"HTTP {e.response.status_code}: {e.response.text[:300]}"}
    except Exception as e:
        return {"ok": False, "error": str(e)[:300]}
