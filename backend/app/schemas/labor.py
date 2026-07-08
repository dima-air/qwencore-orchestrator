"""
@file: labor.py
@description: Pydantic-схемы модуля учёта трудозатрат и ЕСПП.
@created: 2026-03-28
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

# --- EsppConnection ---


def merge_labor_process_scope(single: str, names: list[str]) -> list[str]:
    """Объединяет process_names и устаревшее поле process_name без дубликатов."""
    seen: set[str] = set()
    out: list[str] = []
    for n in names:
        t = str(n).strip()
        if t and t not in seen:
            seen.add(t)
            out.append(t)
    one = (single or "").strip()
    if one and one not in seen:
        out.append(one)
    return out


class EsppConnectionCreate(BaseModel):
    name: str = Field(max_length=128)
    rest_base_url: str = Field(max_length=512)
    web_base_url: str = Field(max_length=512)
    rest_user: str = Field(max_length=256)
    rest_password: str = Field(max_length=512)
    default_view_query: str
    verify_tls: bool = True
    is_active: bool = True
    notes: str | None = None


class EsppConnectionUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=128)
    rest_base_url: str | None = Field(default=None, max_length=512)
    web_base_url: str | None = Field(default=None, max_length=512)
    rest_user: str | None = Field(default=None, max_length=256)
    rest_password: str | None = Field(default=None, max_length=512)
    default_view_query: str | None = None
    is_active: bool | None = None
    verify_tls: bool | None = None
    notes: str | None = None


class EsppConnectionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    rest_base_url: str
    web_base_url: str
    default_view_query: str
    is_active: bool
    verify_tls: bool
    notes: str | None
    created_at: datetime
    updated_at: datetime
    rest_user_hint: str | None = Field(
        default=None,
        description="Укороченная подсказка по сохранённому EsppUser (только GET /espp-connections/{id})",
    )
    hello_sync_notice: str | None = Field(
        default=None,
        description="Предупреждение после POST .../sync-doc-hello (перезапись учётки из hello.py)",
    )


# --- TnkCatalogEntry ---


class TnkCatalogEntryCreate(BaseModel):
    catalog_type: str = Field(max_length=32)
    system_name: str | None = Field(default=None, max_length=256)
    system_type: str | None = Field(default=None, max_length=128)
    process_name: str = Field(max_length=512)
    subprocess_name: str = Field(max_length=512)
    work_kind: str = Field(max_length=512)
    tnk_name: str = Field(max_length=1024)
    assignment: str = Field(max_length=256)
    assignee_code_hint: str | None = Field(default=None, max_length=128)
    resolution: str | None = Field(default=None, max_length=512)
    short_description: str | None = Field(default=None, max_length=1024)
    full_description: str | None = None
    pack_quantity: int = Field(default=1, ge=1)
    sort_order: int = 0


class TnkSystemPair(BaseModel):
    """Уникальная пара (Система, Тип) из каталога ТНК для режима hello.py /create."""

    system_name: str
    system_type: str


class TnkCatalogEntryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    catalog_type: str
    system_name: str | None
    system_type: str | None
    process_name: str
    subprocess_name: str
    work_kind: str
    tnk_name: str
    assignment: str
    assignee_code_hint: str | None
    resolution: str | None
    short_description: str | None
    full_description: str | None
    pack_quantity: int
    sort_order: int
    created_at: datetime
    updated_at: datetime


class TnkCatalogEntryUpdate(BaseModel):
    """Частичное обновление записи каталога ТНК."""

    catalog_type: str | None = Field(default=None, max_length=32)
    system_name: str | None = Field(default=None, max_length=256)
    system_type: str | None = Field(default=None, max_length=128)
    process_name: str | None = Field(default=None, max_length=512)
    subprocess_name: str | None = Field(default=None, max_length=512)
    work_kind: str | None = Field(default=None, max_length=512)
    tnk_name: str | None = Field(default=None, max_length=1024)
    assignment: str | None = Field(default=None, max_length=256)
    assignee_code_hint: str | None = Field(default=None, max_length=128)
    resolution: str | None = Field(default=None, max_length=512)
    short_description: str | None = Field(default=None, max_length=1024)
    full_description: str | None = None
    pack_quantity: int | None = Field(default=None, ge=1)
    sort_order: int | None = None


class TnkBulkDeleteBody(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1, max_length=2000)


class TnkBulkPatchBody(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1, max_length=500)
    patch: TnkCatalogEntryUpdate


class TnkBulkCreateBody(BaseModel):
    entries: list[TnkCatalogEntryCreate] = Field(min_length=1, max_length=200)


class TnkDistinctFieldsResponse(BaseModel):
    process_names: list[str]
    subprocess_names: list[str]
    assignments: list[str]
    system_pairs: list[TnkSystemPair]
    work_kinds: list[str]


class TnkBulkIdsResult(BaseModel):
    updated: int = 0
    deleted: int = 0
    created: int = 0


# --- Executor ---


class ExecutorCreate(BaseModel):
    display_name: str = Field(max_length=255)
    espp_login: str = Field(max_length=256)
    espp_password: str = Field(max_length=512)
    espp_assignee_code: str = Field(max_length=128)
    source_personnel_id: str | None = Field(default=None, max_length=128)
    gender: str | None = Field(default=None, max_length=8)
    user_id: uuid.UUID | None = None
    notes: str | None = None


class ExecutorUpdate(BaseModel):
    display_name: str | None = Field(default=None, max_length=255)
    espp_login: str | None = Field(default=None, max_length=256)
    espp_password: str | None = Field(default=None, max_length=512)
    espp_assignee_code: str | None = Field(default=None, max_length=128)
    source_personnel_id: str | None = Field(default=None, max_length=128)
    gender: str | None = Field(default=None, max_length=8)
    user_id: uuid.UUID | None = None
    is_active: bool | None = None
    notes: str | None = None


class ExecutorRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    display_name: str
    espp_login: str
    espp_password: str
    espp_assignee_code: str
    source_personnel_id: str | None
    gender: str | None
    user_id: uuid.UUID | None
    is_active: bool
    notes: str | None
    created_at: datetime
    updated_at: datetime


class ExecutorProvisionSkipped(BaseModel):
    executor_id: str
    display_name: str
    reason: str


class ExecutorProvisionResponse(BaseModel):
    created: int
    updated: int
    linked: int
    skipped: list[ExecutorProvisionSkipped]


class ExecutorDedupeResponse(BaseModel):
    groups_processed: int
    executors_removed: int
    labor_orders_reassigned: int


# --- Labor ---


class LaborChangeItem(BaseModel):
    recordid: str
    title: str = ""


class LaborChangesResponse(BaseModel):
    items: list[LaborChangeItem]
    last_fetched_at: datetime | None = Field(
        default=None,
        description="Максимальное время загрузки кеша из ЕСПП для этого подключения (UTC).",
    )


class LaborPreviewRequest(BaseModel):
    catalog_type: str = "sdo"
    subprocess_name: str = Field(default="", max_length=512)
    process_name: str = Field(
        default="",
        max_length=512,
        description="Один процесс ТНК (устар.; предпочтительно process_names)",
    )
    process_names: list[str] = Field(
        default_factory=list,
        max_length=64,
        description="Несколько точных имён процесса из ТНК (объединение строк каталога)",
    )
    work_counts: dict[str, int] = Field(default_factory=dict)
    system_name: str | None = Field(default=None, max_length=256)
    system_type: str | None = Field(default=None, max_length=128)
    system_task_counts: dict[str, int] = Field(default_factory=dict)

    @field_validator("process_names", mode="before")
    @classmethod
    def _normalize_process_names(cls, v: object) -> list[str]:
        if v is None:
            return []
        if not isinstance(v, list):
            return []
        out: list[str] = []
        for x in v:
            t = str(x).strip()[:512]
            if t:
                out.append(t)
        return out

    @model_validator(mode="after")
    def _one_plan_mode(self) -> Self:
        sp = (self.subprocess_name or "").strip()
        pn_group = merge_labor_process_scope(self.process_name, self.process_names)
        if sp and pn_group:
            raise ValueError("Задайте либо группу процессов (process_names), либо subprocess_name, не оба")
        has_wc = any(int(v or 0) > 0 for v in self.work_counts.values())
        sub_ok = bool(sp) and has_wc
        proc_ok = bool(pn_group) and has_wc
        sn = (self.system_name or "").strip()
        st = (self.system_type or "").strip()
        sys_ok = bool(sn and st) and any(int(v or 0) > 0 for v in self.system_task_counts.values())
        modes = sum(1 for x in (sub_ok, proc_ok, sys_ok) if x)
        if modes > 1:
            raise ValueError(
                "Укажите ровно один режим: подпроцесс и work_counts, или процесс и work_counts, "
                "или system_name, system_type и system_task_counts"
            )
        if modes == 0:
            raise ValueError(
                "Нужен план: процесс или подпроцесс с объёмами видов работ, либо система с типом и задачами"
            )
        return self


class LaborPreviewResponse(BaseModel):
    planned: list[dict[str, Any]]
    total_orders: int


class LaborExecuteRequest(BaseModel):
    espp_connection_id: uuid.UUID
    executor_id: uuid.UUID
    change_recordid: str = Field(max_length=128)
    catalog_type: str = "sdo"
    subprocess_name: str = Field(default="", max_length=512)
    process_name: str = Field(default="", max_length=512)
    process_names: list[str] = Field(default_factory=list, max_length=64)
    work_counts: dict[str, int] = Field(default_factory=dict)
    system_name: str | None = Field(default=None, max_length=256)
    system_type: str | None = Field(default=None, max_length=128)
    system_task_counts: dict[str, int] = Field(default_factory=dict)

    @field_validator("process_names", mode="before")
    @classmethod
    def _normalize_process_names_exec(cls, v: object) -> list[str]:
        if v is None:
            return []
        if not isinstance(v, list):
            return []
        out: list[str] = []
        for x in v:
            t = str(x).strip()[:512]
            if t:
                out.append(t)
        return out

    @model_validator(mode="after")
    def _one_plan_mode(self) -> Self:
        sp = (self.subprocess_name or "").strip()
        pn_group = merge_labor_process_scope(self.process_name, self.process_names)
        if sp and pn_group:
            raise ValueError("Задайте либо группу процессов (process_names), либо subprocess_name, не оба")
        has_wc = any(int(v or 0) > 0 for v in self.work_counts.values())
        sub_ok = bool(sp) and has_wc
        proc_ok = bool(pn_group) and has_wc
        sn = (self.system_name or "").strip()
        st = (self.system_type or "").strip()
        sys_ok = bool(sn and st) and any(int(v or 0) > 0 for v in self.system_task_counts.values())
        modes = sum(1 for x in (sub_ok, proc_ok, sys_ok) if x)
        if modes > 1:
            raise ValueError(
                "Укажите ровно один режим: подпроцесс и work_counts, или процесс и work_counts, "
                "или system_name, system_type и system_task_counts"
            )
        if modes == 0:
            raise ValueError(
                "Нужен план: процесс или подпроцесс с объёмами видов работ, либо система с типом и задачами"
            )
        return self


class LaborExecuteResponse(BaseModel):
    batch_id: uuid.UUID
    task_id: str
    orders_created: int


class LaborBatchRetryResponse(BaseModel):
    batch_id: uuid.UUID
    task_id: str
    pending_orders: int


class LaborOrderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    batch_id: uuid.UUID
    created_at: datetime
    status: str
    change_recordid: str
    subprocess_name: str
    work_kind: str
    tnk_catalog_entry_id: uuid.UUID | None
    result_log: str | None
    error_message: str | None
    external_order_id: str | None


class LaborOrderListResponse(BaseModel):
    items: list[LaborOrderRead]
    total: int
