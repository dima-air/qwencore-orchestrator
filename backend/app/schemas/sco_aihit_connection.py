"""
@file: sco_aihit_connection.py
@description: Схемы Pydantic для подключений к серверу отчётов АИХ ИТ (модуль СЦО).
@dependencies: pydantic
@created: 2026-03-25
"""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class ScoAihitConnectionCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    base_url: str = Field(..., min_length=1, max_length=512)
    username: str = Field(..., min_length=1, max_length=256)
    password: str = Field(..., min_length=1)
    is_default: bool = False
    is_active: bool = True
    verify_tls: bool = True
    notes: str | None = None


class ScoAihitConnectionUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=128)
    base_url: str | None = Field(None, min_length=1, max_length=512)
    username: str | None = Field(None, min_length=1, max_length=256)
    password: str | None = None
    is_default: bool | None = None
    is_active: bool | None = None
    verify_tls: bool | None = None
    notes: str | None = None


class ScoAihitConnectionRead(BaseModel):
    id: uuid.UUID
    name: str
    base_url: str
    username: str
    password_set: bool
    is_default: bool
    is_active: bool
    verify_tls: bool
    notes: str | None
    created_at: datetime | None
    updated_at: datetime | None

    model_config = {"from_attributes": True}
