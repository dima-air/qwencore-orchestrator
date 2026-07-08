"""
@file: users.py
@description: Схемы каталога пользователей (админ).
@created: 2026-03-27
"""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class UserListItem(BaseModel):
    id: uuid.UUID
    login: str
    full_name: str | None
    email: str | None
    position: str | None
    role: str
    organization_name: str | None
    is_active: bool
    last_activity_at: datetime | None = None


class UserListResponse(BaseModel):
    users: list[UserListItem]
    total: int
    page: int
    limit: int
    total_pages: int


class UserCreateRequest(BaseModel):
    login: str = Field(..., min_length=1, max_length=128)
    password: str = Field(..., min_length=6, max_length=256)
    role: str = Field(default="admin", max_length=32)
    full_name: str | None = Field(default=None, max_length=255)
    email: str | None = Field(default=None, max_length=255)
    position: str | None = Field(default=None, max_length=255)
    organization_name: str | None = Field(default=None, max_length=512)

    @field_validator("email", mode="before")
    @classmethod
    def empty_email_to_none(cls, v: object) -> object:
        if v == "":
            return None
        return v


class UserUpdateRequest(BaseModel):
    password: str | None = Field(default=None, min_length=6, max_length=256)
    role: str | None = Field(default=None, max_length=32)
    full_name: str | None = Field(default=None, max_length=255)
    email: str | None = Field(default=None, max_length=255)
    position: str | None = Field(default=None, max_length=255)
    organization_name: str | None = Field(default=None, max_length=512)
    is_active: bool | None = None

    @field_validator("email", mode="before")
    @classmethod
    def empty_email_to_none(cls, v: object) -> object:
        if v == "":
            return None
        return v


class UserDetailResponse(BaseModel):
    id: uuid.UUID
    login: str
    full_name: str | None
    email: str | None
    position: str | None
    role: str
    organization_name: str | None
    is_active: bool
    created_at: datetime
