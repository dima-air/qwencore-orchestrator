"""
@file: sdo_connection.py
@description: Схемы CRUD подключений СДО.
@created: 2026-03-23
"""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class SdoConnectionBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    base_url: str = Field(
        ...,
        min_length=1,
        max_length=512,
        description=(
            "Корень сайта СДО без завершающего /lms: к нему добавляются lms/service/v2/... и lms/Do. "
            "Пример: https://sdo.example.org или https://sdo-test.example.org/lmstest"
        ),
    )
    appid: str = Field(..., min_length=1, max_length=128)
    environment: str = Field(default="production", max_length=32)
    api_version: str = Field(default="v2", max_length=16)
    is_default: bool = False
    is_active: bool = True
    verify_tls: bool = True
    notes: str | None = None


class SdoConnectionCreate(SdoConnectionBase):
    secretkey: str = Field(..., min_length=1)
    web_login: str | None = Field(default=None, max_length=256)
    web_password: str | None = None


class SdoConnectionUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    base_url: str | None = Field(default=None, min_length=1, max_length=512)
    appid: str | None = Field(default=None, min_length=1, max_length=128)
    secretkey: str | None = None
    environment: str | None = Field(default=None, max_length=32)
    api_version: str | None = Field(default=None, max_length=16)
    is_default: bool | None = None
    is_active: bool | None = None
    verify_tls: bool | None = None
    web_login: str | None = None
    web_password: str | None = None
    notes: str | None = None


class SdoConnectionRead(SdoConnectionBase):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    created_by_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime
    last_health_check: datetime | None
    last_health_status: str | None
    has_web_credentials: bool = False
    #: True только в ответе POST /sdo-connections, если запись не создавали — нашли то же base_url
    reused_existing: bool = False


class SdoPurgeInactiveResult(BaseModel):
    """Ответ POST /sdo-connections/purge-all-inactive."""

    deleted: int


class SdoConnectionHealthResult(BaseModel):
    ok: bool
    status_code: int | None = None
    message: str | None = None


class SdoConnectionSecretsPrefill(BaseModel):
    """Расшифрованные учётные данные для подстановки в форму сценария (только админ)."""

    base_url: str
    appid: str
    secretkey: str
    web_login: str = ""
    web_password: str = ""
