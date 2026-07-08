"""
@file: files.py
@description: Схемы загрузки файлов и извлечения ID.
@created: 2026-03-24
"""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field

SMARTLMS_DIR_BUNDLE_CONTENT_TYPE = "application/x-smartlms-directory-bundle"


class StoredFileRead(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    original_filename: str
    content_type: str | None
    size_bytes: int
    created_at: datetime


class ExtractedIds(BaseModel):
    ids: list[int] = Field(default_factory=list)
    count: int = 0


class DirectoryBundleRead(BaseModel):
    """Ответ POST /files/upload-directory — плоская копия выбранной папки на диске API."""

    id: uuid.UUID
    file_count: int
    total_bytes: int


class DirectoryBundleExcelFiles(BaseModel):
    """Имена .xlsx/.xlsm в загруженной папке (относительные пути)."""

    paths: list[str] = Field(default_factory=list)


class UploadBrowserExcelLayoutResult(BaseModel):
    """Автовыбор раскладки для сценария upload-courses-browser после загрузки Excel."""

    suggested_layout: str = Field(
        ...,
        description="install_simple | install_simple_by_filename | interface_rpa",
    )
    confidence: str = Field(..., description="high | medium | low")
    hints: list[str] = Field(default_factory=list)
    scores: dict[str, int] = Field(default_factory=dict)
