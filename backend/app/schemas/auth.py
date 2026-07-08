"""
@file: auth.py
@description: Схемы входа и токена.
@created: 2026-03-23
"""

from pydantic import BaseModel, Field


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int = Field(..., ge=60, description="Срок жизни access_token в секундах")


class LoginRequest(BaseModel):
    login: str = Field(..., min_length=1, max_length=128)
    password: str = Field(..., min_length=1)
